import pyomo.environ as pyo
from pyomo.opt import SolverFactory
import pandas as pd
import numpy as np
from dataclasses import dataclass
import matplotlib.pyplot as plt
import csv
import os


#-------------------
#Build model
#--------------------

def build_model(DA_df,FCRN_df,FCRD_df,case): #Assuming input length of FCRN_df is 4*DA_df  (should be as defined in Read_data)

    """ 
    #----------------------------------------------------------------------
    Base-case: Only DA  
    #----------------------------------------------------------------------
    """
    m=pyo.ConcreteModel()

    #Sets
    T=list(range(1,len(DA_df)+1)) #Set of quarters
    m.T=pyo.Set(initialize=T)

    #Parameters
    DA_price=dict(zip(T, DA_df["Price"])) #DA-price [EUR/MWh]. #zip parer opp to lister. dict lager nøkkel og verdi. 
    m.DA_price=pyo.Param(m.T, initialize=DA_price) # DA-price [EUR/MWh] in quarter t

    #Variables: 
    m.p_ch=pyo.Var(m.T,within=pyo.NonNegativeReals) #Charching power [MW] in quarter t
    m.p_dis=pyo.Var(m.T,within=pyo.NonNegativeReals) #Discharged power [MW] in quarter t
    m.soc_t=pyo.Var(m.T,within=pyo.NonNegativeReals) #State of charge [MWh] at end of quarter t
    #m.z_t=pyo.Var(m.T,within=pyo.Binary) #Do not need as the efficiencies make sure the model would never charge and discharge at the same time. Might need to add it later, if activation in capacity markets are included.  


    #Objective: Maximize profit = Revuenue - Cost
    
    m.revenue_DA= pyo.Expression(expr=sum(m.p_dis[t]*case["Delta"]*m.DA_price[t] for t in m.T))#Each part is stored as an Expression on the model, so we can read its value after solving.
    m.cost_DA = pyo.Expression(expr=sum(m.p_ch[t]*case["Delta"]*m.DA_price[t] for t in m.T))

    profit=m.revenue_DA-m.cost_DA

    #Constraints: 
    #Charge/ Discharge / SOC-limits: 
    def P_ch_limit_max(m,t): 
        return m.p_ch[t] <= case["P_ch_max"] #Defined as non-neg, do not need lower limit of zero. 

    def P_dis_limit_max(m,t): 
        return m.p_dis[t] <= case["P_dis_max"]

    def SOC_limit_max(m,t): 
        return m.soc_t[t] <= case["SOC_max"]

    def SOC_limit_min(m,t):
        return m.soc_t[t] >= case["SOC_min"]

    m.P_ch_limit_max=pyo.Constraint(m.T, rule=P_ch_limit_max)
    m.P_dis_limit_max=pyo.Constraint(m.T, rule=P_dis_limit_max)
    m.SOC_limit_max=pyo.Constraint(m.T, rule=SOC_limit_max)
    m.SOC_limit_min=pyo.Constraint(m.T, rule=SOC_limit_min)

    #Update state of charge: 
    #SOC_t= last state+ energien batteriet faktisk lader med - energien som faktisk tas ut av batteriet. 
    def SOC_update(m,t):
        if t==1: #Start condition
            return m.soc_t[t] == (case["SOC_init"] + (m.p_ch[t]*case["Eta_ch"] - m.p_dis[t]/case["Eta_dis"])*case["Delta"])
    
        else:   
            return m.soc_t[t] == (m.soc_t[t-1] + (m.p_ch[t]*case["Eta_ch"] - m.p_dis[t]/case["Eta_dis"])*case["Delta"])

    def SOC_end(m): 
        return m.soc_t[len(m.T)]==case["SOC_init"]

    m.SOC_update=pyo.Constraint(m.T, rule=SOC_update)
    m.SOC_end=pyo.Constraint(rule=SOC_end)


    

    """ 
    #----------------------------------------------------------------------
    Adding battery degration
    #----------------------------------------------------------------------
    """

    if case["Battery_degration"]==True: 

        # Total degradation cost
        m.C_deg = pyo.Expression( expr=case["c_deg_cost"] * sum((m.p_ch[t] + m.p_dis[t]) * case["Delta"] for t in m.T))
        
        profit = profit - m.C_deg # Subtract degradation cost from profit


    """ 
    #----------------------------------------------------------------------
    Adding grid tariffs
    #----------------------------------------------------------------------
    """   

    if case["Grid_tariffs"]==True: 

        #Parameters
       
        #checking if we should use summer or winter power charge dependend on the day. (winter = November-April, summer = May-October). Since days are given we will only have summer days. 
        month = int(DA_df["Time_from_to"].iloc[0][3:5]) #"10/04/2026 00:00:00 - ..." -> 4 , this approch is okay because we only got 1 day. 

        if month >= 11 or month <= 4: #November- April 
            C_power_charge = case["Tariff_power_winter"]  
        else:
            C_power_charge = case["Tariff_power_summer"]

        m.C_power_charge=pyo.Param(initialize=C_power_charge) #[EUR/MW/day]


        #Marginal loss rate for injection, assuming input days as given. 
        date = DA_df["Time_from_to"].iloc[0][:10] #"22/09/2026 00:00:00 - ..." -> "22/09/2026"

        if date == "24/06/2026": #week 26
            marginal_day = case["Marginal_injection_day_june24"]
            marginal_night = case["Marginal_injection_night_june24"]
        elif date == "21/09/2026" or date == "22/09/2026": #week 39
            marginal_day = case["Marginal_injection_day_sept21_22"]
            marginal_night = case["Marginal_injection_night_sept_21_22"]
        else:
            raise ValueError("No marginal loss rates in General_data for " + date)

        # OK since all three days have 96 quarters. 
        marginal = {}                          # dict
        for t in m.T:                          # t = 1, 2, ..., 96
            hour = (t-1)//4                 # which hour quarter lays in (0-23), 1,2,3,4->0, 5,6,7,8->1,
            if 6 <= hour <= 21:               # daytime: 6-22
                marginal[t] = marginal_day
            else:                              # night: 22-06
                marginal[t] = marginal_night

        m.marginal = pyo.Param(m.T, initialize=marginal) #Marginal loss rate [-] in quarter t

        #variables 
        m.p_peak= pyo.Var(within=pyo.NonNegativeReals) #peak [MW] power in the optimization horizion 

        #Objective
        m.C_tariff_withdrawl= pyo.Expression(expr = case["Tariff_fixed"] + m.p_peak * m.C_power_charge + sum(m.p_ch[t] * case["Delta"] * (case["Tariff_energy"]+ case["Tariff_tax"]) for t in m.T)) #grid tariff for withdrwal
        m.C_tariff_injection = pyo.Expression(expr = sum( m.p_dis[t] * case["Fixed_injection"] * case["Delta"] for t in m.T ) + sum(m.p_dis[t] * case["Delta"] * m.DA_price[t]* m.marginal[t]  for t in m.T)) #grid tariff for injection. 

        profit= profit- m.C_tariff_withdrawl - m.C_tariff_injection 

        #Constraints 
        def peak_lower_limit(m,t): 
            return m.p_peak >= m.p_ch[t] #p_peak must be at least the charging power in every quarter
             
        m.peak_lower_limit=pyo.Constraint(m.T, rule=peak_lower_limit)

    """ 
    #----------------------------------------------------------------------
    Adding FCR- markets: FCR-N and FCR-D-up 
    #----------------------------------------------------------------------
    """

    FCR_included= case["FCRN_included"] or case["FCRD_included"] #If either FCR-N or FCR-D is included, we need to add the sets and parameters for FCR.

    if FCR_included==True: 

        #Sets
        H=list(range(1,len(FCRN_df)+1)) #Set of hours. Assuming FCRN_df and FCRD_df have the same length, and that it is 4*len(DA_df).
        m.H=pyo.Set(initialize=H)
        m.h_t={t:(t-1)//4 + 1 for t in m.T} #calculating which hour each quarter belongs to. 1,2,3,4->1, 5,6,7,8->2,

        #Parameters
        #FCR-N: 
        FCRN_price= dict(zip(H,FCRN_df["FCRN_Price"])) #FCRN-price[EUR/MW]
        FCRN_volume= dict(zip(H,FCRN_df["FCRN_Volume"])) #Volume bought by Statnett [MW]

        m.FCRN_price=pyo.Param(m.H,initialize=FCRN_price) #FCRN-price[EUR/MW] in hour h
        m.FCRN_volume=pyo.Param(m.H,initialize=FCRN_volume) #Volume bought by Statnett [MW] in hour h

        #FCR-D: 
        FCRD_price_up= dict(zip(H,FCRD_df["FCRD_Price_Up"])) #FCRD_UP-price[EUR/MW]
        FCRD_volume_up= dict(zip(H,FCRD_df["FCRD_Volume_Up"])) #Volume bought by Statnett [MW]
        
        m.FCRD_price_up=pyo.Param(m.H,initialize=FCRD_price_up) #FCRD_UP-price[EUR/MW] in hour h
        m.FCRD_volume_up=pyo.Param(m.H,initialize=FCRD_volume_up) #Volume bought by Statnett [MW] in hour h


        #Variables 
        #FCR-N:
        m.r_FCRN_h=pyo.Var(m.H,within=pyo.NonNegativeReals) #  Symmetric capacity[MW] reserved in FCR-N for hour h, non-neg since its the size of the capacity, not which way it is activated. 
        m.u_FCRN_h=pyo.Var(m.H,within=pyo.Binary) #1 if battery bids in FCR-N in hour h, 0 if not 

        #FCR-D: 
        m.r_FCRD_up_h=pyo.Var(m.H,within=pyo.NonNegativeReals) #  Capacity[MW] reserved in FCR-D up for hour h
        m.u_FCRD_up_h=pyo.Var(m.H,within=pyo.Binary) #1 if battery bids in FCR-D up in hour h, 0 if not

        #Products that are not included in the case are locked to zero
        for h in m.H: 
            if case["FCRN_included"]==False: 
                m.r_FCRN_h[h].fix(0)
                m.u_FCRN_h[h].fix(0)
            if case["FCRD_included"]==False: 
                m.r_FCRD_up_h[h].fix(0)
                m.u_FCRD_up_h[h].fix(0)
                


        #Adding to objective
        m.revenue_FCRN= pyo.Expression(expr=sum(m.r_FCRN_h[h]*m.FCRN_price[h] for h in m.H))
        m.revenue_FCRD_up= pyo.Expression(expr=sum(m.r_FCRD_up_h[h]*m.FCRD_price_up[h] for h in m.H))

        profit=profit+m.revenue_FCRN+m.revenue_FCRD_up

        #Constraints FCR: 
        #Antar etter møte med ANEO at aktiveringen i FCR er såpass liten at den ikke påvirker SOC. 

        #LER-requirement
        #FCRN: LER-requirement(power-requirement): 134% of cleard capacity must be reserved
        #FCRD: 20% of cleared capacity must be reserved in the opposite direction. 

        def LER_req_up(m,t): #Reqirement for up regulation. Up-regulation --> discharche. 
            return (m.p_dis[t] - m.p_ch[t] 
                    + case["FCRN_LER_req"]* m.r_FCRN_h[m.h_t[t]]     #FCR-N: 134 %
                    + m.r_FCRD_up_h[m.h_t[t]]                        #FCR-D up: 100% 
                    <= case["P_dis_max"]) 

        def LER_req_down(m,t): #Reqirement for down regulation. Down-regulation --> charge. 
                return (-m.p_dis[t] + m.p_ch[t] 
                        + case["FCRN_LER_req"]* m.r_FCRN_h[m.h_t[t]]    #FCR-N: 134% 
                        + case["FCRD_LER_req"]*m.r_FCRD_up_h[m.h_t[t]]  #FCR-D up: 20% in opposite direction
                        <= case["P_ch_max"])

        m.LER_req_up=pyo.Constraint(m.T, rule=LER_req_up)
        m.LER_req_down=pyo.Constraint(m.T, rule=LER_req_down)


        #Min-bid size is 0.1 MW in both FCR-N and FCR-D. Max-bid is needed to force u_h to be on if we bid. 
        def min_bid_size_FCRN(m,h):
            return m.r_FCRN_h[h] >= case["FCRN_min_bid"]*m.u_FCRN_h[h]

        def min_bid_size_FCRD_up(m,h):
                    return m.r_FCRD_up_h[h] >= case["FCRD_min_bid"]*m.u_FCRD_up_h[h]

        def max_bid_size_FCRN(m,h): 
                return m.r_FCRN_h[h] <= case["FCRN_max_bid"] *m.u_FCRN_h[h]

        def max_bid_size_FCRD_up(m,h): 
                        return m.r_FCRD_up_h[h] <= case["FCRD_max_bid"] *m.u_FCRD_up_h[h]

        m.min_bid_size_FCRN=pyo.Constraint(m.H, rule=min_bid_size_FCRN)
        m.min_bid_size_FCRD_up=pyo.Constraint(m.H, rule=min_bid_size_FCRD_up)
        m.max_bid_size_FCRN=pyo.Constraint(m.H, rule=max_bid_size_FCRN)
        m.max_bid_size_FCRD_up=pyo.Constraint(m.H, rule=max_bid_size_FCRD_up)
        


        #Edurance-requirement (Energy-requirement): 
        #LER-req: 
        #FCR-N: Must be able to activate capacity for 1h at 100% in each direction. 
        #FCR-D: Mist be able to activate capacity for 20 min (1/3 h) at 100% in the bidding direction. 

        def endurance_req_up(m,t): #Up-regulation --> discharche . 
            return (m.soc_t[t]- 
                    (m.r_FCRN_h[m.h_t[t]]*case["FCRN_Endurance_req"]+ m.r_FCRD_up_h[m.h_t[t]]*case["FCRD_Endurance_req"]) / case["Eta_dis"]  #Pga. tap må lageret tappes for MER enn r: r/Eta_dis.
                    >= case["SOC_min"]) 

        def endurance_req_down(m,t): #Down-regulation --> charge. 
            return (m.soc_t[t]+ 
                    (m.r_FCRN_h[m.h_t[t]]*case["FCRN_Endurance_req"]) * case["Eta_ch"]  #Pga. tap havner MINDRE enn r i lageret: r*Eta_ch.
                    <= case["SOC_max"]) 

        m.endurance_req_up=pyo.Constraint(m.T, rule=endurance_req_up)
        m.endurance_req_down=pyo.Constraint(m.T, rule=endurance_req_down)


        #Endurance also at the START of each quarter.
        #soc_t is the SOC at the END of the quarter. When a new hour starts, the battery must
        #handle the NEW bid at once. The old constraints only check this point with the OLD bid.
        
        def endurance_req_up_start(m,t):
            if t==1: 
                return case["SOC_init"] - (m.r_FCRN_h[m.h_t[t]]*case["FCRN_Endurance_req"] + m.r_FCRD_up_h[m.h_t[t]]*case["FCRD_Endurance_req"]) / case["Eta_dis"] >= case["SOC_min"] 
            else:
                return m.soc_t[t-1] - (m.r_FCRN_h[m.h_t[t]]*case["FCRN_Endurance_req"] + m.r_FCRD_up_h[m.h_t[t]]*case["FCRD_Endurance_req"]) /case["Eta_dis"] >= case["SOC_min"]

        def endurance_req_down_start(m,t):
            if t==1: 
                return case["SOC_init"] + (m.r_FCRN_h[m.h_t[t]]*case["FCRN_Endurance_req"]) * case["Eta_ch"] <= case["SOC_max"]
            else: 
                return m.soc_t[t-1] + (m.r_FCRN_h[m.h_t[t]]*case["FCRN_Endurance_req"]) * case["Eta_ch"] <= case["SOC_max"] 

        m.endurance_req_up_start=pyo.Constraint(m.T, rule=endurance_req_up_start)
        m.endurance_req_down_start=pyo.Constraint(m.T, rule=endurance_req_down_start)
        

        #Also we can not bid in FCR if the volume in that hour is zero (Statnett bought nothing)
        #We assume that we get cleared for a certain precentage of the total volum availanle. 
        def max_volume_FCRN(m,h):
            return m.r_FCRN_h[h] <= m.FCRN_volume[h]*case["FCRN_bid_accepted"]

        def max_volume_FCRD_up(m,h):
             return m.r_FCRD_up_h[h] <= m.FCRD_volume_up[h]*case["FCRD_bid_accepted"]


        m.max_volume_FCRN=pyo.Constraint(m.H, rule=max_volume_FCRN)
        m.max_volume_FCRD_up=pyo.Constraint(m.H, rule=max_volume_FCRD_up)



    #Defining the objective: Maximize profit
    
    m.OBJ=pyo.Objective(expr=profit, sense=pyo.maximize)


    return m
    

#------------
#Solve model 
#--------------
def solve_model(m): 
    opt= SolverFactory('gurobi')#Specify the solver
    m.dual = pyo.Suffix(direction=pyo.Suffix.IMPORT)
    results= opt.solve(m,load_solutions=True) # Solving the model and loading the solution into the model.
    
    if results.solver.termination_condition != pyo.TerminationCondition.optimal: #Checking that the result is optimal. 
        raise ValueError("Optimization did not find an optimal solution")

    """Adding this to extract dual and slack-variables"""
    if hasattr(m, "u_FCRN_h"): #Checking if model has u_FCRN_h. To have dual variables, we can not have binary-variable (MIP), need so solve again as LP. Problem if we have FCR-N.  Both FCR-N and FCR-D up binary variables exist whenever at least one FCR market is included, so checking u_FCRN_h is all we need. 
        for h in m.H:
            m.u_FCRN_h[h].fix(round(m.u_FCRN_h[h].value))    #We lock u_h at its optimal value       
            m.u_FCRD_up_h[h].fix(round(m.u_FCRD_up_h[h].value))
        results = opt.solve(m, load_solutions=True) #Solve again as LP--> will give the same solution as u_h is at its optimal value. Only differnce now is that we get the dual-variables. 

        if results.solver.termination_condition != pyo.TerminationCondition.optimal: #Checking that the result is optimal. 
            raise ValueError("Optimization did not find an optimal solution")

    return results


#---------------------
#Results 
#------------------------

def get_and_save_results(m,DA_df,case,path): 

    results_df = pd.DataFrame({
        "Time_from_to": DA_df["Time_from_to"],
        "Price [EUR/MWh]": [m.DA_price[t] for t in m.T],
        "P_ch [MW]": [m.p_ch[t].value for t in m.T],
        "P_dis [MW]": [m.p_dis[t].value for t in m.T],
        "SOC [MWh]": [m.soc_t[t].value for t in m.T],

    })

    #Summary: one number per part of the objective.
    summary = {
        "Case": case["name"],
        "Profit [EUR]": pyo.value(m.OBJ),
        "DA revenue [EUR]": pyo.value(m.revenue_DA),
        "DA cost [EUR]": pyo.value(m.cost_DA),
    }

    #Energy throughput and number of full cycles (one full cycle = charging and discharging E_max once, N_cycles= Total throghput/ 2*E_nom)
    tot_throughput = sum((m.p_ch[t].value + m.p_dis[t].value) * case["Delta"] for t in m.T)   #[MWh]
    summary["Energy throughput [MWh]"] = tot_throughput
    summary["Full cycles [-]"] = tot_throughput / (2 * case["E_max"])


    #Adding battery degradation if included in case.
    if case["Battery_degration"] == True:
        summary["Degradation cost [EUR]"] = pyo.value(m.C_deg)

    #Adding grid tariffs if included in case.
    if case["Grid_tariffs"] == True:
        summary["Grid tariff withdrawal [EUR]"] = pyo.value(m.C_tariff_withdrawl)
        summary["Grid tariff injection [EUR]"] = pyo.value(m.C_tariff_injection)
        summary["Peak charging power [MW]"] = m.p_peak.value
        results_df["Marginal_inj [-]"] = [m.marginal[t] for t in m.T]  

    #Adding FCR-N if included in case.
    if case["FCRN_included"]== True: 
        results_df["R_FCRN [MW]"] = [m.r_FCRN_h[m.h_t[t]].value for t in m.T]
        results_df["R_FCRN_price"]=[m.FCRN_price[m.h_t[t]] for t in m.T]
        results_df["R_FCRN_volume"]=[m.FCRN_volume[m.h_t[t]] for t in m.T]
        summary["FCR_N revenue [EUR]"]= pyo.value(m.revenue_FCRN)
        summary["Total FCR-N reserved [MW*h]"] = sum(m.r_FCRN_h[h].value for h in m.r_FCRN_h)


    #Adding FCR-D if included in case.
    if case["FCRD_included"]== True: 
        results_df["R_FCRD_up [MW]"] = [m.r_FCRD_up_h[m.h_t[t]].value for t in m.T]
        results_df["R_FCRD_up_price"] = [m.FCRD_price_up[m.h_t[t]] for t in m.T]
        results_df["R_FCRD_up_volume"] = [m.FCRD_volume_up[m.h_t[t]] for t in m.T]
        summary["FCR_D up revenue [EUR]"] = pyo.value(m.revenue_FCRD_up)
        summary["Total FCR-D up reserved [MW*h]"] = sum(m.r_FCRD_up_h[h].value for h in m.r_FCRD_up_h)
    

    """Adding this to extract dual and slack-variables"""
    #Adding dual and slack variables. 

    duals_df = pd.DataFrame({"Time_from_to": DA_df["Time_from_to"]}) #creating empty table for dual-variables. 
    slacks_df = pd.DataFrame({"Time_from_to": DA_df["Time_from_to"]}) #creating empty table for slack-variables. 

    for constraint in m.component_objects(pyo.Constraint): #Goes throgh all constr that has index
        if not constraint.is_indexed(): #checking if constr exsists for several t or h, need this beause if constr is not indexed. Code would crash. 
            summary["Dual " + constraint.name] = m.dual.get(constraint) 
            continue
        idx = [t if constraint.index_set() is m.T else m.h_t[t] for t in m.T] #choose the right index for each constr. 
        duals_df[constraint.name] = [m.dual.get(constraint[i]) for i in idx]
        slacks_df[constraint.name] = [round(constraint[i].slack(), 4) for i in idx]

        
    
    #Save to Excel: one file per case, three sheets
    input_df = pd.DataFrame(list(case.items()), columns=["Parameter", "Value"])     #dict -> table
    summary_df = pd.DataFrame(list(summary.items()), columns=["Result", "Value"])

    with pd.ExcelWriter(path) as writer:
        summary_df.to_excel(writer, sheet_name="Summary", index=False)
        input_df.to_excel(writer, sheet_name="Input", index=False)
        results_df.to_excel(writer, sheet_name="Time series", index=False)
        duals_df.to_excel(writer, sheet_name="Duals", index=False)
        slacks_df.to_excel(writer, sheet_name="Slacks", index=False)


    return results_df, summary

