import pyomo.environ as pyo
from pyomo.opt import SolverFactory
import pandas as pd
import matplotlib.pyplot as plt
import csv
import os
import Read_data as rd 
import BESS_model as BESS
import numpy as np



"""
-------------------------------------
Plotting Results 
-----------------------------------------

"""

def plot_power_limits(path, day, case):

    # Read results from Excel


    day_df = pd.read_excel(path, sheet_name="Time series") #IMPORTANT! assuming the excel-files only contain values for one day. 

    Delta = float(case["Delta"]) # length of one time interval (0.25h)

    hours = [i*Delta for i in range(len(day_df))] #making a list of 0,0.25,0.5,0.75...23.75. In total 96 values.
    edges = [i*Delta for i in range(len(day_df)+1)] #making a list of 0,0.25,0.5,0.75...24. In total 97 values. Every one of the 96 intervals need a start end end. Need this to plot the stairs. 

    # Reserved FCR capacity (zero if not included)
    r_n = day_df["R_FCRN [MW]"] if "R_FCRN [MW]" in day_df else np.zeros(len(day_df)) 
    r_d = day_df["R_FCRD_up [MW]"] if "R_FCRD_up [MW]" in day_df else np.zeros(len(day_df))

    # Power limits with FCR-N
    upper_n = float(case["P_dis_max"]) - float(case["FCRN_LER_req"])*r_n #calculating the power limits with FCRN. How much net power is available for DA-trade. 
    lower_n = -float(case["P_ch_max"]) + float(case["FCRN_LER_req"])*r_n #same but in different direction.

    # Power limits with FCR-N + FCR-D up
    upper_nd = upper_n - r_d #substracting the reserved FCRD capacity for how much net power is availabe for DA-trade, 
    lower_nd = lower_n + float(case["FCRD_LER_req"])*r_d #reserving 20% FCRD in opposite direction as well. 

    # Plot
    fig, ax = plt.subplots(figsize=(10, 3.5))
    ax.bar(hours, day_df["P_dis [MW]"], width=Delta, align="edge", color="tab:orange", label="Discharging") #plotting the actual discharging. aligne= "edge" means that the bar start at the time in hours. Not setting the bar in center over the time. 
    ax.bar(hours, -day_df["P_ch [MW]"], width=Delta, align="edge", color="tab:blue", label="Charging") ##plotting the actual charging 

    # Power limits depending on included markets
    if case["FCRN_included"]:
        ax.stairs(upper_n, edges, color="tab:green", linestyle="--", label="Limit with FCR-N") # plotting the upper limit with FCRN
        ax.stairs(lower_n, edges, color="tab:green", linestyle="--") # plotting the lower limit with FCRN

    if case["FCRD_included"]:
        ax.stairs(upper_nd, edges, color="black", label="Limit with FCR-N + FCR-D up" if case["FCRN_included"] else "Limit with FCR-D up") # plotting the upper limit with FCRD
        ax.stairs(lower_nd, edges, color="black")# plotting the lower limit with FCRD

    ax.axhline(0, color="grey", linewidth=0.8) #drawing a line at zero to separate between charging  and discharging 
    ax.axhline(float(case["P_dis_max"]), color="grey", linestyle=":", linewidth=1, label="Rated power limit") #Power limit
    ax.axhline(-float(case["P_ch_max"]), color="grey", linestyle=":", linewidth=1) #Power limit

    ax.set(xlim=(0, 24), xticks=range(0, 25, 2), xlabel="Hour of day", ylabel="Power [MW]", title=f"Battery power and limits - {day} , {case['name']}")

    ax.legend(fontsize=8, ncol=2)
    ax.grid(alpha=0.3)

    plt.tight_layout()
    plt.savefig(os.path.join(os.path.dirname(path),f"P_limit_{day.replace('/', '-')}_{case['name']}.pdf"))
    plt.close()



def plot_soc_limits(path, day, case):

    # Read Excel
    day_df = pd.read_excel(path, sheet_name="Time series") #IMPORTANT! assuming the excel-files only contain values for one day. 
    
    Delta = float(case["Delta"])

    # Time axis
    edges = [i*Delta for i in range(len(day_df)+1)]  #making a list of 0,0.25,0.5,0.75...24. In total 97 values. Every one of the 96 intervals need a start end end. Need this to plot the stairs. 

    # Reserved FCR capacity (zero if not included)
    r_n = day_df["R_FCRN [MW]"] if "R_FCRN [MW]" in day_df else np.zeros(len(day_df)) 
    r_d = day_df["R_FCRD_up [MW]"] if "R_FCRD_up [MW]" in day_df else np.zeros(len(day_df))
    

    # SOC limits with FCR
    lower = float(case["SOC_min"]) + ( #SOC-min
        r_n * float(case["FCRN_Endurance_req"]) + #How long FCRN should be able to deliver the reserved capacity
        r_d * float(case["FCRD_Endurance_req"])  #How long FCRD should be able to deliver the reserved capacity
    ) / float(case["Eta_dis"]) #dividing by efficiency beacuse power is lost on the way out--> need to send more. 

    upper = float(case["SOC_max"]) - ( #SOC-max
        r_n * float(case["FCRN_Endurance_req"]) * float(case["Eta_ch"]) # #How long FCRN should be able to deliver the reserved capacity. Multipling by efficiency beacuse power is lost on the way in--> do in practice receive less .
        #FCRD- not included since we do not charge from the grid (no FCRD down)
    )

    # Actual SOC
    soc = [float(case["SOC_init"])] + day_df["SOC [MWh]"].tolist() #making a list of the soc at all times during the 24 hours. Must include the start. 

    # Plot
    fig, ax = plt.subplots(figsize=(5,3.5))

    

    if case["FCRN_included"] or case["FCRD_included"]:
        # Available SOC range with FCR
        ax.fill_between(edges[:-1], lower, upper, step="post", color="tab:green", alpha=0.2, label="Available SOC range with FCR") #filling the area, edges[:-1]:dropping the last value, need it to be the same length as upper and lower-> means we are missing filling in the last quarter . step="post": means that the value is kept constant until the next timestep. 
        ax.stairs(lower, edges, color="tab:orange", linestyle="--") #plotting min SOC line with FCR
        ax.stairs(upper, edges, color="tab:blue", linestyle="--") #plotting max SOC line with FCR

    # Actual SOC
    ax.plot(edges, soc, color="tab:green", linewidth=2, label="SOC")

    # Original SOC limits
    ax.axhline(float(case["SOC_min"]), color="grey", linestyle=":", label="SOC limits")
    ax.axhline(float(case["SOC_max"]), color="grey", linestyle=":")

    ax.set(xlim=(0, 24),
           xticks=range(0, 25, 2),
           xlabel="Hour of day",
           ylabel="SOC [MWh]",
           title=f"State of charge - {day}, {case['name']} ")

    ax.legend(fontsize=8,loc="lower center", ncol=3, framealpha=0.9)
    ax.grid(alpha=0.3)

    plt.tight_layout()
    plt.savefig(os.path.join(os.path.dirname(path),f"SOC_{day.replace('/', '-')}_{case['name']}.pdf"))
    plt.close()


def plot_soc_dual_value(path, day, case): 

    # Read Excel
    day_df = pd.read_excel(path, sheet_name="Time series")
    duals = pd.read_excel(path, sheet_name="Duals")

    price = day_df["Price [EUR/MWh]"]
    w = duals["SOC_update"]

    Delta = float(case["Delta"])
    # Time axis
    edges = [i*Delta for i in range(len(day_df)+1)]

    # Plot
    fig, ax = plt.subplots(figsize=(10, 3.5))
    
    eta_ch = float(case["Eta_ch"])
    eta_dis = float(case["Eta_dis"])

    c_ch = 0.0   # extra cost per MWh charged [EUR/MWh] --> value
    c_dis = 0.0  # extra cost per MWh discharged [EUR/MWh] -->becomes a series if grid tariffs are included
    if case["Battery_degration"] == True: 
        c_ch += float(case["c_deg_cost"])
        c_dis += float(case["c_deg_cost"])
    if case["Grid_tariffs"] == True:
        c_ch += float(case["Tariff_energy"]) + float(case["Tariff_tax"]) # withdrawl tariff on charging for each quarter. p_peak not inluded as it cannot be calculated each quarter
        c_dis += float(case["Fixed_injection"])  + day_df["Marginal_inj [-]"] * price #injection tariff on discharging for each quarter. 
        

    charge_thr = w * eta_ch - c_ch        # charge if DA price is below this. w is series. 
    discharge_thr = w / eta_dis + c_dis   # discharge if DA price is above this

    ax.stairs(discharge_thr, edges, baseline=charge_thr, fill=True, color="tab:green", alpha=0.2, label="Range between charging and discharging thresholds") #Filling the area between the two thresholds

    # SOC dual value and DA price
    ax.stairs(w, edges, color="tab:green", linewidth=2, label="Value of stored energy")
    ax.stairs(price, edges, color="black", label="DA price")

    ax.set(xlim=(0, 24), xticks=range(0, 25, 2),
           xlabel="Hour of day", ylabel="EUR/MWh",
           title=f"DA Price and Value of Stored Energy\n{day}, {case['name']}")

    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)

    plt.tight_layout()
    plt.savefig(os.path.join(os.path.dirname(path), f"soc_dual_value{day.replace('/', '-')}_{case['name']}.pdf"))
    plt.close()



def plot_upward_values(path, day, case, show_price):

    # Read Excel
    day_df = pd.read_excel(path, sheet_name="Time series")
    duals = pd.read_excel(path, sheet_name="Duals")

    price = day_df["Price [EUR/MWh]"]
    w = duals["SOC_update"]

    Delta = float(case["Delta"])
    # Time axis
    edges = [i*Delta for i in range(len(day_df)+1)]

    # Plot: one extra panel on top if the prices are shown
    if show_price==True:
        fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(12, 8.5), sharex=True)
    else:
        fig, (ax2, ax3) = plt.subplots(2, 1, figsize=(12, 6), sharex=True)

    eta_ch = float(case["Eta_ch"])
    eta_dis = float(case["Eta_dis"])
    alpha_N = float(case["FCRN_LER_req"])
    alpha_D = float(case["FCRD_LER_req"])

    c_dis = 0.0  # extra cost per MWh discharged [EUR/MWh] -->becomes a series if grid tariffs are included
    if case["Battery_degration"] == True:
        c_dis += float(case["c_deg_cost"])
    if case["Grid_tariffs"] == True:
        c_dis += float(case["Fixed_injection"])  + day_df["Marginal_inj [-]"] * price #injection tariff on discharging for each quarter.

    discharge_thr = w / eta_dis + c_dis   # discharge if DA price is above this

    # Value of 1 MW upward power in each market [EUR/MW]
    DA_value = (price - discharge_thr).clip(lower=0)      # the value above the threshold--> DA profit of discharging, clip(lower=0) sets all negative numbers to zero. 
    FCRN_value = day_df["R_FCRN_price"] / alpha_N         # gives the payment per MW bid. Ex if the price is 15EUR/MWh, and you must reserve 134%--> price is 11,2 per MW bid. 
    FCRD_value = day_df["R_FCRD_up_price"]

    # Upward power used in each market [MW]
    p_dis = day_df["P_dis [MW]"]
    p_FCRN = alpha_N * day_df["R_FCRN [MW]"] #134% av reseved capacity
    p_FCRD = day_df["R_FCRD_up [MW]"]


    #Downward power used in each market [MW], plotted as negative
    p_ch = day_df["P_ch [MW]"]
    p_FCRN_down = alpha_N * day_df["R_FCRN [MW]"]          # FCR-N requires alpha_N in both directions
    p_FCRD_down = alpha_D * day_df["R_FCRD_up [MW]"]        # FCR-D up requires alpha_D downwards


    if show_price==True: 
        # Top: value per MW upward power
        ax1.stairs(DA_value, edges, color="black", label="DA price - discharging threshold") #edges have 97 values. 
        ax1.stairs(FCRN_value, edges, color="tab:blue", label=f"FCR-N price / {alpha_N}")
        ax1.stairs(FCRD_value, edges, color="tab:orange", label="FCR-D up price")
        ax1.set(ylabel="EUR/MW", title=f"Value of upward power - {day}, {case['name']}")
        ax1.legend(fontsize=8, loc="upper center", ncol=3, framealpha=0.9) 
        ax1.grid(alpha=0.3)
    

    # Middel: use of upower
    ax2.bar(edges[:-1], p_dis, width=Delta, align="edge", color="black", label="DA discharge") #edges[:-1]: all edges except the last one. align= "edge", makes the bar start at the edge and go to the left.Not centered. 
    ax2.bar(edges[:-1], p_FCRN, width=Delta, align="edge", bottom=p_dis, color="tab:blue", label=f"FCR-N ({alpha_N} x bid)") #bottom=p_DA, makes the FCRN bar start where the DA bar ends. 
    ax2.bar(edges[:-1], p_FCRD, width=Delta, align="edge", bottom=p_dis + p_FCRN, color="tab:orange", label="FCR-D up")
    ax2.bar(edges[:-1], -p_ch, width=Delta, align="edge", color="tab:green", label="DA charge")
    ax2.bar(edges[:-1], -p_FCRN_down, width=Delta, align="edge", bottom=-p_ch, color="tab:blue")
    ax2.bar(edges[:-1], -p_FCRD_down, width=Delta, align="edge", bottom=-p_ch - p_FCRN_down, color="tab:orange")
    ax2.axhline(0, color="black", linewidth=0.8)
    ax2.axhline(5, color="black", linewidth=0.8) #Power limit
    ax2.axhline(-5, color="black", linewidth=0.8) #Power limit 
    ax2.set(ylabel="Power [MW]\n(+ up, - down)", title="Power dispatch")
    ax2.legend(fontsize=8, loc="lower center", ncol=4, framealpha=0.9)
    ax2.grid(alpha=0.3)



    #Bottom: SOC with FCR range

    #Reserved FCR capacity (zero if not included)
    r_n = day_df["R_FCRN [MW]"]
    r_d = day_df["R_FCRD_up [MW]"]

    # SOC limits with FCR
    lower = float(case["SOC_min"]) + (  #SOC-min
        r_n * float(case["FCRN_Endurance_req"]) +  #How long FCRN should be able to deliver the reserved capacity
        r_d * float(case["FCRD_Endurance_req"])    #How long FCRD should be able to deliver the reserved capacity
    ) / eta_dis  #dividing by efficiency beacuse power is lost on the way out--> need to send more.

    upper = float(case["SOC_max"]) - (  #SOC-max
        r_n * float(case["FCRN_Endurance_req"]) * eta_ch  #How long FCRN should be able to deliver the reserved capacity. Multipling by efficiency beacuse power is lost on the way in--> do in practice receive less .
        #FCRD- not included since we do not charge from the grid (no FCRD down)
    )

    # Actual SOC
    soc = [float(case["SOC_init"])] + day_df["SOC [MWh]"].tolist() #making a list of the soc at all times during the 24 hours. Must include the start. 

    # Available SOC range with FCR
    ax3.fill_between(edges, list(lower) + [lower.iloc[-1]], list(upper) + [upper.iloc[-1]], step="post", color="tab:green", alpha=0.2, label="Available SOC range with FCR") #filling the area, edges[:-1]:dropping the last value, need it to be the same length as upper and lower-> means we are missing filling in the last quarter . step="post": means that the value is kept constant until the next timestep. 
    ax3.stairs(lower, edges, color="tab:orange", linestyle="--") #plotting min SOC line with FCR
    ax3.stairs(upper, edges, color="tab:blue", linestyle="--") #plotting max SOC line with FCR    
    ax3.plot(edges, soc, color="tab:green", linewidth=2, label="SOC")#Actual SOC
    ax3.axhline(float(case["SOC_min"]), color="grey", linestyle=":", label="SOC limits")
    ax3.axhline(float(case["SOC_max"]), color="grey", linestyle=":")
    ax3.set(xlim=(0, 24), xticks=range(0, 25, 2), xlabel="Hour of day", ylabel="SOC [MWh]",title="State of charge")
    ax3.legend(fontsize=8, loc="lower center", ncol=3, framealpha=0.9)
    ax3.grid(alpha=0.3)


    plt.tight_layout()
    plt.savefig(os.path.join(os.path.dirname(path), f"upward_values{day.replace('/', '-')}_{case['name']}.pdf"))
    plt.close()


    


def plot_profit_allocation(paths, days, cases, rot=0):
    
    """
    Revenue per market (positive) and costs (negative) for every case, one panel per day.
    paths : dict {(day, case): path to the result Excel file}
    """

    colors = ["black", "tab:blue", "tab:orange", "tab:red", "tab:purple"]

    fig, axes = plt.subplots(1, len(days), figsize=(11, 4.5), sharey=True) #create figure with one panel each day. (1,len(days))-> gives one row and three colums -> three panels side by side, one for each day. sharey=True, makes all panels share y-axis.

    for ax, day in zip(axes, days): #zip couple panel nr 1 with day nr 1. 
        rows = {} #empty, to be filled with one row per case. 
        profits = {} #empty, storing profit for each case. 
        for case in cases: #read the numbers for each case
            s = pd.read_excel(paths[(day, case)], sheet_name="Summary").set_index("Result")["Value"] #reads the excel file with sheet name = "Summary". set_index("Result")["Value"] makes the Result colums into index-es, and the following value is ["Value"] is corresponding value column.you can find the value by searching the index. 
            s = s.fillna(0)  # makes empy cells into zero. 
            rows[case] = {
                "DA (net)": s["DA revenue [EUR]"] - s["DA cost [EUR]"], #DA-profit
                "FCR-N": s.get("FCR_N revenue [EUR]", 0), #FCRN-profit: .get--> get the value if row exists, if not give 0. 
                "FCR-D up": s.get("FCR_D up revenue [EUR]", 0),#FCRD-profit: .get--> get the value if row exists, if not give 0. 
                "Degradation": -s["Degradation cost [EUR]"], #Negative because it is a cost
                "Grid tariff":-(s.get("Grid tariff withdrawal [EUR]", 0) + s.get("Grid tariff injection [EUR]", 0)) #.get gives 0 if the row does not exist (no grid tariffs),#Total grid cost: Negative because it is a cost
            }

            profits[case] = s["Profit [EUR]"]

        df = pd.DataFrame(rows).T.astype(float)  # makes a table with one case per column-> .T--> transpose the table, making it into one case per row. .astype(float)= making sure everthing is numbers and not text. 

        # stacked=True: positive values are stacked upwards, negative downwards
        df.plot(kind="bar", stacked=True, ax=ax, color=colors, width=0.7, legend=False, rot=rot) #stacked=True, puts the values on top of each other. (separates between posistive and negative values). color= colours give one color for each component. 

        for bars in ax.containers:
            ax.bar_label(bars, labels=[f"{v:.0f}" if abs(v)>=200 else "" for v in bars.datavalues], label_type="center", fontsize=7, color="white")

        # Profit = sum of revenues and costs, shown above bar. 
        profit = df.sum(axis=1) #sums each row. 
        top = df.clip(lower=0).sum(axis=1)  #finding the top of the bar. Setting all negative costs to zero, and summing the rest-> gives the right height. 
        for i in range(len(profit)): #for all four cases 
            ax.text(i, top.iloc[i], f"{profit.iloc[i]:.0f}", ha="center", va="bottom", fontsize=8) #writing text in the figure at a spesific point. 


        ax.axhline(0, color="black", linewidth=0.8)
        ax.set_title(day, fontsize=10)
        ax.grid(axis="y", alpha=0.3) #give only vertical lines. 
        ax.set_axisbelow(True)

    axes[0].set_ylabel("EUR per day") #set y-label only on first panel
    handles, labels = axes[0].get_legend_handles_labels() #gives the explanation for each segement. Need only to extract fromm first panel, as all paneles have the same labels.
    fig.legend(handles, labels, loc="lower center", ncol=5, fontsize=8, frameon=False)

    plt.tight_layout(rect=(0, 0.06, 1, 1))
    first_path = list(paths.values())[0]  # any result file, they are all in the same folder
    plt.savefig(os.path.join(os.path.dirname(first_path), f"Profit_allocation.pdf"))
    plt.close()



def plot_power_dispatch(path, day, case):

    # Read Excel
    day_df = pd.read_excel(path, sheet_name="Time series")

    Delta = float(case["Delta"])
    # Time axis
    edges = [i*Delta for i in range(len(day_df)+1)]

    # Plot
    fig, ax2 = plt.subplots(figsize=(5,3.5))

    alpha_N = float(case["FCRN_LER_req"])
    alpha_D = float(case["FCRD_LER_req"])

    # Reserved FCR capacity (zero if not included)
    r_n = day_df["R_FCRN [MW]"] if "R_FCRN [MW]" in day_df else np.zeros(len(day_df))
    r_d = day_df["R_FCRD_up [MW]"] if "R_FCRD_up [MW]" in day_df else np.zeros(len(day_df))

    # Upward power used in each market [MW]
    p_dis = day_df["P_dis [MW]"]
    p_FCRN = alpha_N * r_n #134% av reseved capacity
    p_FCRD = r_d


    #Downward power used in each market [MW], plotted as negative
    p_ch = day_df["P_ch [MW]"]
    p_FCRN_down = alpha_N * r_n          # FCR-N requires alpha_N in both directions
    p_FCRD_down = alpha_D * r_d          # FCR-D up requires alpha_D downwards


    # Middel: use of upower
    ax2.bar(edges[:-1], p_dis, width=Delta, align="edge", color="black", label="DA discharge") #edges[:-1]: all edges except the last one. align= "edge", makes the bar start at the edge and go to the left.Not centered.
    if case["FCRN_included"]:
        ax2.bar(edges[:-1], p_FCRN, width=Delta, align="edge", bottom=p_dis, color="tab:blue", label=f"FCR-N ({alpha_N} x bid)") #bottom=p_DA, makes the FCRN bar start where the DA bar ends.
    if case["FCRD_included"]:
        ax2.bar(edges[:-1], p_FCRD, width=Delta, align="edge", bottom=p_dis + p_FCRN, color="tab:orange", label="FCR-D up")
    ax2.bar(edges[:-1], -p_ch, width=Delta, align="edge", color="tab:green", label="DA charge")
    if case["FCRN_included"]:
        ax2.bar(edges[:-1], -p_FCRN_down, width=Delta, align="edge", bottom=-p_ch, color="tab:blue")
    if case["FCRD_included"]:
        ax2.bar(edges[:-1], -p_FCRD_down, width=Delta, align="edge", bottom=-p_ch - p_FCRN_down, color="tab:orange")
    ax2.axhline(0, color="black", linewidth=0.8)
    ax2.axhline(float(case["P_dis_max"]), color="black", linewidth=0.8) #Power limit
    ax2.axhline(-float(case["P_ch_max"]), color="black", linewidth=0.8) #Power limit
    ax2.set(xlim=(0, 24), xticks=range(0, 25, 2), xlabel="Hour of day", ylabel="Power [MW]\n(+ up, - down)", title=f"Power dispatch - {day}, {case['name']}")
    ax2.legend(fontsize=8, loc="lower center", ncol=4, framealpha=0.9)
    ax2.grid(alpha=0.3)


    plt.tight_layout()
    plt.savefig(os.path.join(os.path.dirname(path), f"power_dispatch{day.replace('/', '-')}_{case['name']}.pdf"))
    plt.close()



def plot_upward_price(path, day, case):

    # Read Excel
    day_df = pd.read_excel(path, sheet_name="Time series")
    duals = pd.read_excel(path, sheet_name="Duals")

    price = day_df["Price [EUR/MWh]"]
    w = duals["SOC_update"]

    Delta = float(case["Delta"])
    # Time axis
    edges = [i*Delta for i in range(len(day_df)+1)]

    # Plot
    fig, ax1 = plt.subplots(figsize=(10,3.5))

    eta_dis = float(case["Eta_dis"])
    alpha_N = float(case["FCRN_LER_req"])

    c_dis = 0.0  # extra cost per MWh discharged [EUR/MWh] -->becomes a series if grid tariffs are included
    if case["Battery_degration"] == True:
        c_dis += float(case["c_deg_cost"])
    if case["Grid_tariffs"] == True:
        c_dis += float(case["Fixed_injection"])  + day_df["Marginal_inj [-]"] * price #injection tariff on discharging for each quarter.

    discharge_thr = w / eta_dis + c_dis   # discharge if DA price is above this

    # Value of 1 MW upward power in each market [EUR/MW]
    DA_value = (price - discharge_thr).clip(lower=0)      # the value above the threshold--> DA profit of discharging, clip(lower=0) sets all negative numbers to zero.


    # Top: value per MW upward power
    ax1.stairs(DA_value, edges, color="black", label="DA price - discharging threshold") #edges have 97 values.
    if case["FCRN_included"]:
        FCRN_value = day_df["R_FCRN_price"] / alpha_N         # gives the payment per MW bid. Ex if the price is 15EUR/MWh, and you must reserve 134%--> price is 11,2 per MW bid.
        ax1.stairs(FCRN_value, edges, color="tab:blue", label=f"FCR-N price / {alpha_N}")
    if case["FCRD_included"]:
        FCRD_value = day_df["R_FCRD_up_price"]
        ax1.stairs(FCRD_value, edges, color="tab:orange", label="FCR-D up price")
    ax1.set(xlim=(0, 24), xticks=range(0, 25, 2), xlabel="Hour of day", ylabel="EUR/MW", title=f"Value of upward power - {day}")
    ax1.legend(fontsize=8, loc="upper center", ncol=3, framealpha=0.9)
    ax1.grid(alpha=0.3)


    plt.tight_layout()
    plt.savefig(os.path.join(os.path.dirname(path), f"upward_price{day.replace('/', '-')}_{case['name']}.pdf"))
    plt.close()


def plot_market_allocation(paths, days, cases, rot=0):

    """
    Share of the upward power over the day used in each market, for every case, one panel per day.
    paths : dict {(day, case name): path to the result Excel file}
    cases : list of case dictionaries to plot
    """

    markets = ["DA discharge", "FCR-N", "FCR-D up", "Unused"]
    colors = ["black", "tab:blue", "tab:orange", "lightgrey"]

    fig, axes = plt.subplots(1, len(days), figsize=(11, 4), sharey=True) #one row, with three panels. one panel per day, sharing the y-axis (sharey=True)

    for ax, day in zip(axes, days): #zip couple panel nr 1 with day nr 1.
        rows = {} #one row per case
        for case in cases:
            day_df = pd.read_excel(paths[(day, case["name"])], sheet_name="Time series")
            total = float(case["P_dis_max"]) * 24 / float(case["Delta"]) #available upward power: 5 MW in all 96 quarters

            DA = day_df["P_dis [MW]"].sum() / total * 100 #only discharging, as charging uses downward power
            FCRN = float(case["FCRN_LER_req"]) * day_df.get("R_FCRN [MW]", pd.Series(0)).sum() / total * 100 #1.34 x bid. .get gives 0 if the column does not exist
            FCRD = day_df.get("R_FCRD_up [MW]", pd.Series(0)).sum() / total * 100
            rows[case["name"]] = [DA, FCRN, FCRD, 100 - DA - FCRN - FCRD] #unused is the rest

        df = pd.DataFrame(rows, index=markets).T #one row per case, one column per market
        df.plot(kind="bar", stacked=True, ax=ax, color=colors, width=0.7, legend=False, rot=rot), #kind= bar, one bar per row (case). Stacked =True, adding on top of each other. ax=ax, drawing in the correct panel. 
        ax.set(title=day, ylim=(0, 100))

    axes[0].set_ylabel("Share of upward power [%]")

    # Legend with only the markets included in the plotted cases
    included = [True, any(c["FCRN_included"] for c in cases), any(c["FCRD_included"] for c in cases), True] #DA_disharge = True, FCRN_inclued = True if included in at at least one of the cases. Same for FCRD_included. Unused=True always. 
    handles, labels = axes[0].get_legend_handles_labels()#extracting the boxes and names from the first panel
    handles = [h for h, inc in zip(handles, included) if inc] #only keeping the hanldes that are True from included. 
    labels = [l for l, inc in zip(labels, included) if inc] #only keeping the labels that are True from included. 
    fig.legend(handles, labels, loc="lower center", ncol=len(labels), frameon=False) #One explanatpion for the whole figure. 

    plt.tight_layout(rect=(0, 0.06, 1, 1))
    names = "".join(c["name"].replace("Case ", "") for c in cases) #e.g. "12" for Case 1 and 2
    plt.savefig(os.path.join(os.path.dirname(list(paths.values())[0]), f"Market_allocation_cases_{names}.pdf"))
    plt.close()




def plot_dispatch_and_soc(path, day, case): #(new) power dispatch (top) and SOC (bottom) in one figure, sharing the time axis

    # Read Excel
    day_df = pd.read_excel(path, sheet_name="Time series") #IMPORTANT! assuming the excel-files only contain values for one day. 

    Delta = float(case["Delta"])

    # Time axis
    edges = [i*Delta for i in range(len(day_df)+1)]  #making a list of 0,0.25,0.5,0.75...24. In total 97 values. Every one of the 96 intervals need a start end end. Need this to plot the stairs. 

    alpha_N = float(case["FCRN_LER_req"])
    alpha_D = float(case["FCRD_LER_req"])

    # Reserved FCR capacity (zero if not included)
    r_n = day_df["R_FCRN [MW]"] if "R_FCRN [MW]" in day_df else np.zeros(len(day_df)) 
    r_d = day_df["R_FCRD_up [MW]"] if "R_FCRD_up [MW]" in day_df else np.zeros(len(day_df))

    # Plot
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(6.3, 4.2), sharex=True) #(new) two panels on top of each other, sharing the x-axis

    #------------------------------
    # (new) Top panel: power dispatch (from plot_power_dispatch)
    #------------------------------

    # Upward power used in each market [MW]
    p_dis = day_df["P_dis [MW]"]
    p_FCRN = alpha_N * r_n #134% av reseved capacity
    p_FCRD = r_d

    #Downward power used in each market [MW], plotted as negative
    p_ch = day_df["P_ch [MW]"]
    p_FCRN_down = alpha_N * r_n          # FCR-N requires alpha_N in both directions
    p_FCRD_down = alpha_D * r_d          # FCR-D up requires alpha_D downwards

    # Middel: use of upower
    ax1.bar(edges[:-1], p_dis, width=Delta, align="edge", color="black", label="DA discharge") #edges[:-1]: all edges except the last one. align= "edge", makes the bar start at the edge and go to the left.Not centered.
    if case["FCRN_included"]:
        ax1.bar(edges[:-1], p_FCRN, width=Delta, align="edge", bottom=p_dis, color="tab:blue", label=f"FCR-N ({alpha_N} x bid)") #bottom=p_DA, makes the FCRN bar start where the DA bar ends.
    if case["FCRD_included"]:
        ax1.bar(edges[:-1], p_FCRD, width=Delta, align="edge", bottom=p_dis + p_FCRN, color="tab:orange", label="FCR-D up")
    ax1.bar(edges[:-1], -p_ch, width=Delta, align="edge", color="tab:green", label="DA charge")
    if case["FCRN_included"]:
        ax1.bar(edges[:-1], -p_FCRN_down, width=Delta, align="edge", bottom=-p_ch, color="tab:blue")
    if case["FCRD_included"]:
        ax1.bar(edges[:-1], -p_FCRD_down, width=Delta, align="edge", bottom=-p_ch - p_FCRN_down, color="tab:orange")
    ax1.axhline(0, color="black", linewidth=0.8)
    ax1.axhline(float(case["P_dis_max"]), color="black", linewidth=0.8) #Power limit
    ax1.axhline(-float(case["P_ch_max"]), color="black", linewidth=0.8) #Power limit
    ax1.set(ylabel="Power [MW]\n(+ up, - down)",
            ylim=(-1.7*float(case["P_ch_max"]), 1.1*float(case["P_dis_max"])), #(new) extra space below -5 MW for the legend
            yticks=range(-4, 5, 2)) #(new) only ticks within the power limits
    ax1.legend(fontsize=8, loc="lower center", ncol=4, framealpha=0.9)
    ax1.grid(alpha=0.3)

    #------------------------------
    # (new) Bottom panel: SOC with limits (from plot_soc_limits)
    #------------------------------

    # SOC limits with FCR
    lower = float(case["SOC_min"]) + ( #SOC-min
        r_n * float(case["FCRN_Endurance_req"]) + #How long FCRN should be able to deliver the reserved capacity
        r_d * float(case["FCRD_Endurance_req"])  #How long FCRD should be able to deliver the reserved capacity
    ) / float(case["Eta_dis"]) #dividing by efficiency beacuse power is lost on the way out--> need to send more. 

    upper = float(case["SOC_max"]) - ( #SOC-max
        r_n * float(case["FCRN_Endurance_req"]) * float(case["Eta_ch"]) # #How long FCRN should be able to deliver the reserved capacity. Multipling by efficiency beacuse power is lost on the way in--> do in practice receive less .
        #FCRD- not included since we do not charge from the grid (no FCRD down)
    )

    # Actual SOC
    soc = [float(case["SOC_init"])] + day_df["SOC [MWh]"].tolist() #making a list of the soc at all times during the 24 hours. Must include the start. 

    if case["FCRN_included"] or case["FCRD_included"]:
        # Available SOC range with FCR
        ax2.fill_between(edges[:-1], lower, upper, step="post", color="tab:green", alpha=0.2, label="Available SOC range with FCR") #filling the area, edges[:-1]:dropping the last value, need it to be the same length as upper and lower-> means we are missing filling in the last quarter . step="post": means that the value is kept constant until the next timestep. 
        ax2.stairs(lower, edges, color="tab:orange", linestyle="--") #plotting min SOC line with FCR
        ax2.stairs(upper, edges, color="tab:blue", linestyle="--") #plotting max SOC line with FCR

    # Actual SOC
    ax2.plot(edges, soc, color="tab:green", linewidth=2, label="SOC")

    # Original SOC limits
    ax2.axhline(float(case["SOC_min"]), color="grey", linestyle=":", label="SOC limits")
    ax2.axhline(float(case["SOC_max"]), color="grey", linestyle=":")

    ax2.set(xlim=(0, 24),
            xticks=range(0, 25, 2),
            xlabel="Hour of day",
            ylabel="SOC [MWh]",
            ylim=(float(case["SOC_min"]) - 0.4*float(case["SOC_max"]), 1.05*float(case["SOC_max"])), #(new) extra space below SOC_min for the legend
            yticks=range(0, int(float(case["SOC_max"]))+1, 2)) #(new) only ticks within the SOC limits

    ax2.legend(fontsize=8,loc="lower center", ncol=3, framealpha=0.9)
    ax2.grid(alpha=0.3)

    plt.tight_layout()
    plt.savefig(os.path.join(os.path.dirname(path),f"Dispatch_SOC_{day.replace('/', '-')}_{case['name']}.pdf")) #(new) file name
    plt.close()