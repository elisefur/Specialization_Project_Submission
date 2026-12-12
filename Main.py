import Read_data as rd 
import BESS_model as BESS
import Plot_results as pr
import os
import pandas as pd


"""
#-----------------------------------------
#General settings 
#---------------------------------------

"""

AREA ="NO3"  #Choosen area. 
DA_df_year=rd.read_DA_prices(rd.DA_DATA_PATH,AREA)
cases = rd.read_general_data_cases(rd.GENERAL_DATA_PATH) #List with one dict per sheet

DAYS=["24/06/2026","21/09/2026","22/09/2026"] #choosen days to run code. 

RUN_MODEL       = True # if True, model is run. 
PLOT_CASES      = True #if True, plots for each case and day are made from the Excel files
PLOT_COMPARISON = True #if True, profit and market allocation for all cases are plotted

RUN_SENSITIVITY = True #if True, the sensitivity analysis on Case 4 is run
PLOT_SENSITIVITY= True
SENS_FOLDER = os.path.join(rd.FOLDER, "Sensitivity Analysis") #The folder the sensitivity-analysis results are saved in. 

os.makedirs(rd.RESULTS_FOLDER, exist_ok=True) #Creates the folders if they do not exist
os.makedirs(SENS_FOLDER, exist_ok=True)


"""
#--------------------------------------
#Repeated functions 
#-------------------------------------

"""


def get_market_data(DAY): #get DA_df, FCRN_df, FCRD_df for the right day. 
    DA_df = DA_df_year[DA_df_year["Time_from_to"].str.startswith(DAY)]        #Keep only the chosen day
    DA_df = DA_df.reset_index(drop=True)                           #Row numbers 0, 1, 2, ... again
    FCRN_df=rd.read_FCRN_D1_prices(rd.FCR_D1_DATA_PATH,DA_df,AREA) #Like lang som DA_df med samme datoer/timer
    FCRD_df=rd.read_FCRD_D1_prices(rd.FCR_D1_DATA_PATH,DA_df,AREA) #Like lang som DA_df med samme datoer/timer
    return DA_df, FCRN_df, FCRD_df


def result_path(folder, DAY, name): # path to the excel file for one day and case
    return os.path.join(folder, f"Results_{DAY.replace('/', '-')}_{name}.xlsx") #/ not allowed, replace with - . Adding the name of the case. 


def select_cases(names):
    return [case for case in cases if case["name"] in names]




"""
#-----------------------------
#Run each case for each day
#---------------------------

"""

if RUN_MODEL:
    for DAY in DAYS:
        DA_df, FCRN_df, FCRD_df = get_market_data(DAY)

        #Running each case for each day. 
        for case in cases:
            excel_path = result_path(rd.RESULTS_FOLDER, DAY, case["name"])

            #Create model
            m = BESS.build_model(DA_df, FCRN_df, FCRD_df, case)
            
            #Solve model
            BESS.solve_model(m)
            
            #Save results to excel 
            BESS.get_and_save_results(m, DA_df, case, excel_path)


"""
#-----------------------------------------------
#Plot results 
#-----------------------------------------

"""

if PLOT_CASES:
    for DAY in DAYS:
        for case in cases:
            excel_path = result_path(rd.RESULTS_FOLDER, DAY, case["name"])

            #pr.plot_power_limits(excel_path, DAY, case)
            pr.plot_soc_limits(excel_path, DAY, case)
            pr.plot_soc_dual_value(excel_path, DAY, case)

            pr.plot_power_dispatch(excel_path, DAY, case)
            #pr.plot_dispatch_and_soc(excel_path, DAY, case)

            if case["FCRN_included"] and case["FCRD_included"]: 
                pr.plot_upward_values(excel_path, DAY, case, show_price = True)
                pr.plot_upward_price(excel_path, DAY, case)



"""
#----------------------------------------------
#Plot total profit allocation for all cases 
#--------------------------------------

"""


if PLOT_COMPARISON:
    case_names = ["Case 1", "Case 2", "Case 3", "Case 4"]
    paths = {(d, c): result_path(rd.RESULTS_FOLDER, d, c) for d in DAYS for c in case_names}

    pr.plot_profit_allocation(paths, DAYS, case_names)

    #pr.plot_market_allocation(paths, DAYS, select_cases(["Case 1"]))
    #pr.plot_market_allocation(paths, DAYS, select_cases(["Case 1", "Case 2"]))
    #pr.plot_market_allocation(paths, DAYS, select_cases(["Case 1", "Case 3"]))
    pr.plot_market_allocation(paths, DAYS, select_cases(["Case 1", "Case 2", "Case 3", "Case 4"]))



"""
#----------------------------------
#Sensitivity Analysis (only on case 4)
#----------------------------------

"""

if RUN_SENSITIVITY:
    case_4 = cases[-1] #Case 4 is the last sheet of general data .

    sensitivities = { 
        "FCRN_bid_accepted": [0.05, 0.10, 0.20],   #share A_N of the procured FCR-N volume. half, base, double. Must have the same name as in "General_data"
        "FCRD_bid_accepted": [0.05, 0.10, 1.00],   #share A_D of the procured FCR-D up volume. half, base, the entire procured volume
        "c_deg_cost":        [0, 15, 30],          #degradation cost [EUR/MWh].no degradation cost, base, double
        "Grid_tariffs":      [False, True],        ##grid tariffs on or off. without, base
    }

    rows = [] #one row per run, collected in a table at the end

    for DAY in DAYS:
        # Market data for the day (same as in the main loop)
        DA_df, FCRN_df, FCRD_df = get_market_data(DAY) #only keeping the choosen day. 

        for parameter, values in sensitivities.items(): #items() gives both the key (parameter), and the value (value) from the dictonary. 
            for value in values: #goes throgh all the values for that spesific key. 
                case = dict(case_4) #copy of Case 4, so the original is not changed
                case[parameter] = value #changing one parameter in case 4-dict. 

                m = BESS.build_model(DA_df, FCRN_df, FCRD_df, case) #build model

                BESS.solve_model(m) #solve model
                
                case["name"] = f"Case 4_{parameter}_{value}" #gives this iteration a name, used to save excel under the right name 
                excel_path = os.path.join(SENS_FOLDER, f"Results_{DAY.replace('/', '-')}_{case['name']}.xlsx")
                
                BESS.get_and_save_results(m, DA_df, case, excel_path) #create and save excel file. 
    
                # Want to extract the key results, by reading in the newly created file. Reading in form the "Summary"-sheet. 
                s = pd.read_excel(excel_path, sheet_name="Summary").set_index("Result")["Value"].fillna(0) #set_index("Result")["Value"]-> "Result" is now the index name, not 1. can extract s["Profit[EUR]"] directly . 
                rows.append({
                    "Day": DAY,
                    "Parameter": parameter,
                    "Value": value,
                    "Profit [EUR]": s["Profit [EUR]"],
                    "DA (net) [EUR]": s["DA revenue [EUR]"] - s["DA cost [EUR]"],
                    "FCR-N [EUR]": s.get("FCR_N revenue [EUR]", 0),
                    "FCR-D up [EUR]": s.get("FCR_D up revenue [EUR]", 0),
                    "Degradation [EUR]": -s["Degradation cost [EUR]"],
                    "Grid tariff [EUR]": -(s.get("Grid tariff withdrawal [EUR]", 0) + s.get("Grid tariff injection [EUR]", 0)),
                    "DA throughput [MWh]": s["Energy throughput [MWh]"],
                    "FCR-N reserved [MW h]": s["Total FCR-N reserved [MW*h]"],
                    "FCR-D up reserved [MW h]": s["Total FCR-D up reserved [MW*h]"],
                }) #Adding all the values as a new row in rows. 
                
    sens_df = pd.DataFrame(rows) #turning the matrix into a dataframe-> one table with all runs. 
    sens_df.to_excel(os.path.join(SENS_FOLDER, "Sensitivity_summary.xlsx"), index=False) #Send the table to excel. 


if PLOT_SENSITIVITY:
    case_4 = cases[-1]

    #choosing the runs and give them shorter names
    sens = {"Base":       "Case 4_FCRN_bid_accepted_0.1",   #dictonary: {short name :name of the excel file}
            "A_N 0.05":   "Case 4_FCRN_bid_accepted_0.05",
            "A_N 0.2":    "Case 4_FCRN_bid_accepted_0.2",
            "A_D 0.05":   "Case 4_FCRD_bid_accepted_0.05",
            "A_D 1.0":    "Case 4_FCRD_bid_accepted_1.0",
            "c_deg 0":    "Case 4_c_deg_cost_0",
            "c_deg 30":   "Case 4_c_deg_cost_30",
            "No tariffs": "Case 4_Grid_tariffs_False"}

    paths = {(d, short): result_path(SENS_FOLDER, d, long) for d in DAYS for short, long in sens.items()}  #sens.items()-> (key, value )for each run: short = "A_N 0.05", long = "Case 4_FCRN_bid_accepted_0.05"
    sens_cases = [dict(case_4, name=short) for short in sens]   #copy of Case 4 with the short name. Total 8 dictonaries. 

    pr.plot_market_allocation(paths, DAYS, sens_cases, rot=90) #rot=90, rotate bar lables. 
    #pr.plot_profit_allocation(paths, DAYS, list(sens.keys()), rot=90)
