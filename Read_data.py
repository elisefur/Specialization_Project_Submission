import pyomo.environ as pyo
from pyomo.opt import SolverFactory
import pandas as pd
import matplotlib.pyplot as plt
import csv
import os

#Read-data file

#------------
#File paths 
#-------------
FOLDER = os.path.dirname(os.path.abspath(__file__)) #The folder this file is in ("New structure")
INPUT_FOLDER = os.path.join(FOLDER, "Input")        #New structure/Input
RESULTS_FOLDER = os.path.join(FOLDER, "Results")    #New structure/Results¨

GENERAL_DATA_PATH = os.path.join(INPUT_FOLDER, "General_data.xlsx")
DA_DATA_PATH = os.path.join(INPUT_FOLDER, "Day_ahead_prices_okt2025_okt2026.csv")#Given per quarter (from october 2025 to october 2026)
FCR_D1_DATA_PATH = os.path.join(INPUT_FOLDER, "FCR_D1_okt25_okt26.xlsx")      #Given per hour. Choose only D1 for now. (from october 2025 to october 2026)


"""
-------------------------
Read input data 
--------------------------

"""

def read_general_data_cases(path): 
    #Reads all sheets in the "General_data.xlsx", and return them as a list (with one dict per sheet. 

    sheets=pd.read_excel(path, sheet_name=None, header=None, index_col=0)

    cases=[]
    for sheet_name, df in sheets.items(): 
        values= df[1].dropna() #chooses the second column. Removes empty rows. 
        values.index = values.index.str.strip() # Removing space : ex: "Grid tariffs " -> "Grid tariffs"
        p=values.to_dict()

        #Pandas turn the number 1 into True. To fix this we create flags that says these paramters are bool, all others are float. 
        FLAGS = ["Battery_degration", "Grid_tariffs", "FCRN_included", "FCRD_included"]
        for key in p:
            if key in FLAGS:
                p[key]=bool(p[key])
            else: 
                p[key]=float(p[key])
                
        p["name"]=sheet_name
        cases.append(p)

    return cases


def read_DA_prices(path, AREA):
    #Reads the DA-prices for the chosen area from the csv-file and turns it into a DataFrame.
    DA_df = pd.read_csv(path, sep=";")       #The file uses ; between the columns

    # Check missing, zero, and negative DA prices before preprocessing
    print("Missing DA prices:", DA_df[AREA + " Price (EUR)"].isna().sum())
    print("Zero DA prices:", (DA_df[AREA + " Price (EUR)"] == 0).sum())
    print("Negative DA prices:", (DA_df[AREA + " Price (EUR)"] < 0).sum())


    #Time_from_to in the same format as before: "01/01/2026 00:00:00 - 01/01/2026 00:15:00"
    start = DA_df["Delivery Start (CET)"].str.replace(".", "/")    #"01.01.2026 00:00:00" -> "01/01/2026 00:00:00"
    end = DA_df["Delivery End (CET)"].str.replace(".", "/")

    DA_df = pd.DataFrame({
        "Time_from_to": start + " - " + end,
        "Price": DA_df[AREA + " Price (EUR)"],     #Price column for the chosen area
    })

    return DA_df




def read_FCRN_D1_prices(path,DA_df,AREA): 
    #Reads the FCR-N prices for the xlsx-file and turn it into a dataframe. 
    #Price data
    FCRN_df= pd.read_excel(path, sheet_name="FCR_prices_D1_okt25-okt26")
    
    FCRN_df = FCRN_df[FCRN_df["Area"] == AREA].copy()     #Keeping only choosen area. Copy to make a independent dataframe.

    #Checking missing FCR-D prices and volumes before preprocessing. 
    print("Missing FCR-N prices before preprocessing:", FCRN_df["FCR-N Price EUR/MW"].isna().sum()) #no missing, isna() is data pandas categorises as missing (NaN).  
    print("Missing FCR-N volumes before preprocessing:", FCRN_df["FCR-N Volume MW"].isna().sum())  #no missing, so no need to add other checks.

    #Continue preprocessing 
    FCRN_df["Hour"] = FCRN_df["Time(Local)"].str[:13].str.replace(".", "/")   #"01.01.2026 00:00:00 +01:00" -> "01/01/2026 00"
    FCRN_df["FCRN_Price"] = pd.to_numeric(FCRN_df["FCR-N Price EUR/MW"].str.replace(",", ".")) #no empty values in this column, so no need to fillna
    FCRN_df["FCRN_Volume"] = FCRN_df["FCR-N Volume MW"] #no empty values in this column, so no need to fillna

    
    # Get one hour for every four DA quarters (including repeated hours). Needed because of summertime and wintertime. Then some hours/dates are the same. .reset_index(drop=True) gir en indeks som starter på 0.
    DA_hours = DA_df["Time_from_to"].str[:13].iloc[::4].reset_index(drop=True)# str[:13], extracting date and first 2 characters--> ex: 01/01/202600 .  iloc[::4] means we take every fourth row, starting from the first row. reset_index(drop=Trie) creates new index starting from 0, increasing with 1. Gets 0,1,2,3 instead of 0,4,8,12. 

    FCRN_df = FCRN_df[FCRN_df["Hour"].isin(DA_hours)].reset_index(drop=True) # Keep only FCR hours corresponding to the selected DA period

    if FCRN_df["Hour"].tolist() != DA_hours.tolist():# Check that the hours in FCRN are identical to the hours in DA. If not, raise an error.
        raise ValueError("FCR-N hours do not match DA hours")

    FCRN_df = FCRN_df[["Hour", "FCRN_Price", "FCRN_Volume"]]

    return FCRN_df




def read_FCRD_D1_prices(path,DA_df,AREA):
    #Reads the FCR-D prices from the xlsx-file and turns it into a dataframe
    #ANTAGELSE: The file has only one FCR-D column. We assume these are the FCR-D up prices and volumes.
    FCRD_df = pd.read_excel(path, sheet_name="FCR_prices_D1_okt25-okt26")
    FCRD_df = FCRD_df[FCRD_df["Area"] == AREA].copy()     #Keeping only chosen area.

    #Checking missing FCR-D prices and volumes before preprocessing. 
    print("Missing FCR-D prices before preprocessing:", FCRD_df["FCR-D Price EUR/MW"].isna().sum())
    print("Missing FCR-D volumes before preprocessing:", FCRD_df["FCR-D Volume MW"].isna().sum())
    print("Zero FCR-D volumes before preprocessing:", (FCRD_df["FCR-D Volume MW"] == 0).sum())
    print("FCR-D prices with zero volume before preprocessing:", ((FCRD_df["FCR-D Volume MW"] == 0) & FCRD_df["FCR-D Price EUR/MW"].notna()).sum()) #Number of hours with zero volume and price is given (notna() gives non-NaN values)
    print("Missing FCR-D prices with positive volume before preprocessing:", (FCRD_df["FCR-D Price EUR/MW"].isna() & (FCRD_df["FCR-D Volume MW"] > 0)).sum()) #missing price (NaN) while volume is positive. 

    #Continue preprocessing 
    FCRD_df["Hour"] = FCRD_df["Time(Local)"].str[:13].str.replace(".", "/")   #"01.01.2026 00:00:00 +01:00" -> "01/01/2026 00"
    FCRD_df["FCRD_Price_Up"] = pd.to_numeric(FCRD_df["FCR-D Price EUR/MW"].str.replace(",", ".")).fillna(0)  #"4,70" -> 4.7, empty -> 0
    FCRD_df["FCRD_Volume_Up"] = FCRD_df["FCR-D Volume MW"] #no empty values in this column, so no need to fillna.

    # Get one hour for every four DA quarters (including repeated hours). Needed because of summertime and wintertime. Then some hours/dates are the same. reset_index(drop=True) gir en indeks som starter på 0.
    DA_hours = DA_df["Time_from_to"].str[:13].iloc[::4].reset_index(drop=True)

    FCRD_df = FCRD_df[FCRD_df["Hour"].isin(DA_hours)].reset_index(drop=True)# Keep only FCR hours corresponding to the selected DA period

    if FCRD_df["Hour"].tolist() != DA_hours.tolist():# Check that the hours in FCRD are identical to the hours in DA. If not, raise an error.
        raise ValueError("FCR-D hours do not match DA hours")

    FCRD_df= FCRD_df[["Hour", "FCRD_Price_Up", "FCRD_Volume_Up"]]

    return FCRD_df



