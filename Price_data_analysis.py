import pandas as pd
import matplotlib.pyplot as plt
import Read_data as rd 


"""
----------------------------------
Checking the input data
--------------------------------

"""

def check_data_DA(DA_df):
    # Check the processed DA data
    print("---------- DA ----------")
    print("Number of quarters:", len(DA_df))
    print("Missing values per column:")
    print(DA_df.isna().sum())
    print("Duplicate values in Time_from_to column:", DA_df["Time_from_to"].duplicated().sum())

    #Quarters per day. Should be 96 (92 when summer time starts, 100 when it ends).
    quarters_per_day = DA_df["Time_from_to"].str[:10].value_counts(sort=False)
    print("Days without 96 quarters:", quarters_per_day[quarters_per_day != 96].to_dict())



def check_data_FCR(FCR_df, DA_df, name):
    # Check the processed FCR data
    print("----------", name, "----------")
    print("Number of hours:", len(FCR_df))
    print("Missing values per column:", FCR_df.isna().sum())
    print("Duplicate values in Hour column:", FCR_df["Hour"].duplicated().sum())

    #Check that each FCR hour corresponds to four DA quarters
    if len(DA_df) != 4 * len(FCR_df):
        raise ValueError("Number of FCR hours does not match DA quarters")


def find_days_with_negative_and_zero_DA_prices(DA_df): 
    dates = DA_df["Time_from_to"].str[:10]

    print("Days with negative DA prices :", dates[DA_df["Price"] < 0].value_counts())
    print("\nDays with zero DA prices:", dates[DA_df["Price"] == 0].value_counts())


def statistics(DA_df,FCRN_df,FCRD_df): 

     # Select prices
    DA_price = DA_df["Price"]
    FCRN_price = FCRN_df["FCRN_Price"]
    FCRD_price = FCRD_df.loc[FCRD_df["FCRD_Volume_Up"] > 0, "FCRD_Price_Up"] #.loc, let us choose rows and colums 
        

    # Descriptive statistics
    stats = pd.DataFrame({
        "DA": DA_price.describe(percentiles=[0.05, 0.25, 0.5, 0.75, 0.95, 0.99]), #describ() is a build in function in Pandas that gives different statistics. Defined the precentiles to include 0.05, 0.95 and 0.99 this is normally not included in the default. 
        "FCR-N": FCRN_price.describe(percentiles=[0.05, 0.25, 0.5, 0.75, 0.95, 0.99]),
        "FCR-D up": FCRD_price.describe(percentiles=[0.05, 0.25, 0.5, 0.75, 0.95, 0.99])
    })

    print(stats.round(2))
    




"""
-------------------------------------
Plotting the input data 
-----------------------------------------

"""


def plot_monthly_median(DA_df, FCRN_df, FCRD_df):

    # Only include FCR-D hours with positive procured volume (same assumption as in the other plots)
    FCRD_df = FCRD_df[FCRD_df["FCRD_Volume_Up"] > 0]

    DA_day = DA_df.groupby(DA_df["Time_from_to"].str[:10])            #DA grouped per day ("13/01/2026 08:15 - ..." -> "13/01/2026")
    FCRN_day = FCRN_df.groupby(FCRN_df["Hour"].str[:10])               #FCR-N per day ("13/01/2026 08" -> "13/01/2026")
    FCRD_day = FCRD_df.groupby(FCRD_df["Hour"].str[:10])               #FCR-D up per day


    daily = pd.DataFrame({ #putting the three colums beside each other, and the rows are matched for each day. 
        "DA_spread": DA_day["Price"].max() - DA_day["Price"].min(),    #Highest minus lowest DA price
        "FCRN_mean": FCRN_day["FCRN_Price"].mean(),     #Average FCR-N price
        "FCRD_mean": FCRD_day["FCRD_Price_Up"].mean(),  #Average FCR-D up price (empty before 13 Jan 2026)
        "FCRD_min_volume": FCRD_day["FCRD_Volume_Up"].min(),  #Lowest FCR-D up volume
    })

    
    daily["Month"] = daily.index.str[3:5].astype(int)# Month of each day: "13/01/2026" -> "01" -> 1


    #Median of the daily values for each month. Median: a few extreme days do not change the picture.
    monthly = daily.groupby("Month")[["DA_spread", "FCRN_mean", "FCRD_mean"]].median()
    monthly = monthly.reindex([10, 11, 12, 1, 2, 3, 4, 5, 6, 7, 8, 9])   #Start in October (first month in the data)

    axes=monthly.plot(kind="bar", subplots=True, legend=False, rot=0, figsize=(8, 7), #kind ="bar" gives bars, subplots="TRue " gives one figure per column. , rot=0, makes the month number stand straight. 
                 color=["grey", "blue", "orange"],
                 title=["DA spread [EUR/MWh]", "FCR-N price [EUR/MW per hour]", "FCR-D up price [EUR/MW per hour]"])
    
    # Labels on the axes
    axes[0].set_ylabel("EUR/MWh")
    axes[1].set_ylabel("EUR/MW per hour")
    axes[2].set_ylabel("EUR/MW per hour")
    axes[2].set_xlabel("Month")
    axes[2].set_xticklabels(["Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep"])
    
    plt.tight_layout()
    plt.show()




"""
-------------------------------------------
Finding the representative days 
------------------------------------------

"""


def find_simulation_days(DA_df, FCRN_df, FCRD_df):
    DA_day = DA_df.groupby(DA_df["Time_from_to"].str[:10])             #DA grouped per day ("13/01/2026 08:15 - ..." -> "13/01/2026"). One group per day. One group: Colums: Time_from_to and Price. 96 rows. 
    FCRN_day = FCRN_df.groupby(FCRN_df["Hour"].str[:10])               #FCR-N per day ("13/01/2026 08" -> "13/01/2026")
    FCRD_day = FCRD_df.groupby(FCRD_df["Hour"].str[:10])               #FCR-D up per day

    daily = pd.DataFrame({                                    #One row per day
        "DA_spread": DA_day["Price"].max() - DA_day["Price"].min(),   #Highest minus lowest DA price in the day. 
        "DA_min": DA_day["Price"].min(),                              #Lowest DA price
        "FCRN_mean": FCRN_day["FCRN_Price"].mean(),           #Average FCR-N price
        "FCRD_mean": FCRD_day["FCRD_Price_Up"].mean(),        #Average FCR-D up price
        "FCRD_min_volume": FCRD_day["FCRD_Volume_Up"].min(),  #Lowest FCR-D up volume
    })

    print("All days: ", len(daily))

    # Keep only days where FCR-D up is procured in all hours
    daily = daily[daily["FCRD_min_volume"] > 0] #adding after so we remove all days where this is not true. 
    print("Days with FCR-D up in all hours:", len(daily))

    daily= daily[daily["DA_min"] > 0] #keeping only the days with positive price values. 
    print("Days with FCR-D up in all hours and postive DA-prices :", len(daily))

    columns = ["DA_spread", "FCRN_mean", "FCRD_mean"] #The three markets
    days = daily[columns]
    median = days.median() #Give three values. One median for each market. 

    # A) Typical day: Deviation from the median in percent for each market. 
    deviation = (abs(days - median) / median).sum(axis=1) #Gives a matrix. sum(axis=1): adding the three markets for each day--> giving one result for each day--> one vector. 
    typical_day = deviation.idxmin()#The day with the smallest deviation, gives the index of the row. 
    
    # B) and C): Days with high DA spread (top 10 %). Among these, choose the day that ranks highest in DA + FCR price
    
    p90 = days.quantile(0.90) #Give three values. One for each market. 
    rank = days.rank(pct=True) #Give a matrix.Rank of each day in each market ( pct=true, gives value share between 0 and 1: 0 = lowest, 1 = highest), makes the markets comparable

    high_DA = days["DA_spread"] >= p90["DA_spread"]  #Gives a True or False for each day. 238 rows. 
    low_FCRN = days["FCRN_mean"] < median["FCRN_mean"]  #Give a True or False for each day. 238 rows. 

    best_FCRN_day = (rank["DA_spread"] + rank["FCRN_mean"])[high_DA].idxmax() #rank["DA-spread"]+ rank["FCRN_mean"], adding their rankes and give a value between 0 and 2. [high_DA] is only keeping the values where highDA==true, idmax() gives the index with the highest sum. 
    best_FCRD_day = (rank["DA_spread"] + rank["FCRD_mean"])[high_DA & low_FCRN].idxmax() #same as above, but [high_DA & low_FCR] must bith be true. 

    print("Typical day:", typical_day)
    print("High DA + FCR-N:", best_FCRN_day)
    print("High DA + FCR-D:", best_FCRD_day)


"""
------------------------------
Plotting representative days  
---------------------------------------

"""

def plot_selected_days(DA_df, FCRN_df, FCRD_df, days):

    fig, axes = plt.subplots(3, 1, figsize=(10, 6), sharex=True)
    fcr_axes = []

    for ax1, day in zip(axes, days):

        # Select the chosen day
        DA_day = DA_df[DA_df["Time_from_to"].str.startswith(day)]
        FCRN_day = FCRN_df[FCRN_df["Hour"].str.startswith(day)]
        FCRD_day = FCRD_df[FCRD_df["Hour"].str.startswith(day)]

        ax2 = ax1.twinx() #create two axes. 
        fcr_axes.append(ax2)

        # Plot prices
        DA_line = ax1.stairs(DA_day["Price"], [i/4 for i in range(97)],color="black", label="DA") #[i/4 for i in range(97)] makes the x-axis go from 0 to 24 in steps of 0.25 (15 minuites). 97 becuse each 96 quarters needs a start and an end point.  
        FCRN_line = ax2.stairs(FCRN_day["FCRN_Price"], range(25),color="blue", label="FCR-N")  #range(25) gives all 24 hours a start and stop. 
        FCRD_line = ax2.stairs(FCRD_day["FCRD_Price_Up"], range(25), color="orange", label="FCR-D up")  #range(25) gives all 24 hours a start and stop. 

        # Axes
        ax1.set_ylabel("DA [EUR/MWh]")
        ax2.set_ylabel("FCR [EUR/MW/h]")
        ax1.set_title(day, fontsize=10)
        ax1.set_xlim(0, 24)
        ax1.grid(alpha=0.3)

    # Same y-axis scales for all days
    da_max = max(ax.get_ylim()[1] for ax in axes) #same axis range for each plot. 
    for ax1, ax2 in zip(axes, fcr_axes):
        ax1.set_ylim(0, da_max)
        ax2.set_ylim(0, ax2.get_ylim()[1])   # FCR axis adjusted to each day, so the variation within the day is visible

    # Common legend and x-axis
    axes[2].set_xlabel("Hour of day")
    axes[2].set_xticks(range(0, 25, 2))

    fig.legend(handles=[DA_line, FCRN_line, FCRD_line], loc="upper center", ncol=3)

    plt.tight_layout(rect=[0, 0, 1, 0.95])
    plt.show()


def day_characteristics(DA_df, FCRN_df, FCRD_df, days):

    #using the same start of the code as find_simulation_days()
    DA_day = DA_df.groupby(DA_df["Time_from_to"].str[:10])             
    FCRN_day = FCRN_df.groupby(FCRN_df["Hour"].str[:10])               
    FCRD_day = FCRD_df.groupby(FCRD_df["Hour"].str[:10])               

    daily = pd.DataFrame({                                    #One row per day
        "DA price [EUR/MWh]": DA_day["Price"].mean(), #this is changed, taking the mean instead. 
        "DA price spread [EUR/MWh]": DA_day["Price"].max() - DA_day["Price"].min(),  
        "FCR-N price [EUR/MW]": FCRN_day["FCRN_Price"].mean(),                     
        "FCR-D up price [EUR/MW]": FCRD_day["FCRD_Price_Up"].mean(),               
        "FCR-N procured volume [MW]": FCRN_day["FCRN_Volume"].mean(), #new   
        "FCR-D up procured volume [MW]": FCRD_day["FCRD_Volume_Up"].mean(), #new, taking the mean instead
    })

    #Only keeping the choosen day. 
    table = daily.loc[days].T 
    print(table)



if __name__== "__main__": # Kjøres bare når denne filen startes direkte, ikke når den importeres fra en annen 

    AREA= "NO3"
    
    DA_df=rd.read_DA_prices(rd.DA_DATA_PATH, AREA)
    FCRD_df=rd.read_FCRD_D1_prices(rd.FCR_D1_DATA_PATH, DA_df, AREA)
    FCRN_df=rd.read_FCRN_D1_prices(rd.FCR_D1_DATA_PATH, DA_df, AREA)

    #Checking input data 
    check_data_DA(DA_df)
    check_data_FCR(FCRN_df, DA_df, "FCR-N")
    check_data_FCR(FCRD_df, DA_df, "FCR-D")
    statistics(DA_df, FCRN_df, FCRD_df)
    
    #Identified zero and negative values in DA_data--> want to identify these days. 
    find_days_with_negative_and_zero_DA_prices(DA_df)

    #Plotting the input data
    plot_monthly_median(DA_df, FCRN_df, FCRD_df)

    #Finding the represenative days. (Also checking the requirements of the days match those described in the report)
    find_simulation_days(DA_df, FCRN_df, FCRD_df)
    
    #Plot selected days
    DAYS=["24/06/2026","21/09/2026", "22/09/2026"] # From find_simulation_days. 
    plot_selected_days(DA_df, FCRN_df, FCRD_df, DAYS)

    #Characteristics of selected days
    day_characteristics(DA_df, FCRN_df, FCRD_df, DAYS)

















