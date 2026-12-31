# -*- coding: utf-8 -*-
"""
Created on Wed Oct 21 23:17:56 2026

@author: brian

This module contains functions for cleaning the raw efflux data. This module
will be imported into other scripts meant for cleaning specific efflux
datasets. The efflux datasets will be gathered using a Licor smart chamber and
a Licor gas analyzer, either a 7810 (which measures fluxes for both CO2 &
methane) or an 870 (which only measures CO2 flux)
"""
import pandas as pd
import openpyxl
import os
from scipy.stats import linregress


def extractData(jsonDictionary):
    """
    This function takes a dictionary that was created from the json file
    containing a dataset and then extracts data and metadata from the
    dictionary. This function is assuming that there are no erroneous
    observations that did not have their fluxes calculated.

    Parameters
    ----------
    jsonDictionary : dictionary
        A dictionary created from the json file that contains a flux dataset
        from a specific date.

    Returns
    -------
    1. A dataframe containing the metadata and a dataframe containing either only
    CO2 flux data (if the data was collected by an 870) or both CO2 and methane
    fluxes (if the data was collected by a 7810)

    2. A dataframe containing the metadata

    3. A dataframe containing the measurements that were forcefully interrupted
    """
    dataset = jsonDictionary["datasets"]
    metadata = []
    co2fluxData = []
    methaneFluxData = []
    interruptedIDtags = []
    byTimestamps = []
    for observation in dataset:
        idTag = list(observation.keys())[0]
        observationLowerLevel = observation[idTag]
        remark = observationLowerLevel["remark"]
        reps = observationLowerLevel["reps"]
        if bool(reps) == True:
            """A dictionary evaluates to True if it's not empty and to False
            if it's empty. This dictionary is empty if the person operating
            the tablet controlling the Smart Chamber decided to stop the
            measurement process on the tablet."""
            rep1 = reps["REP_1"]
            header = rep1["header"]
            gasAnalyzer = header["InstrumentModel"]
            footer = rep1["footer"]
            data = rep1["data"]
            
            # Extracting metadata
            metadata.append([idTag, remark, gasAnalyzer, header["Area"], header["Offset"], header["ChamVolume"], header["IrgaVolume"], header["TotalVolume"], header["Date"], footer["P_o"], footer["T_o"], footer["W_o"]])
    
            # Extracting flux data
            fluxes = footer["fluxes"]
            if gasAnalyzer.endswith("870"):
                co2flux = fluxes[0]
            elif gasAnalyzer.endswith("7810"):
                methaneFlux = fluxes[0]
                if methaneFlux["name"] == "ch4":
                    methaneFluxData.append([idTag, methaneFlux["F_o"], methaneFlux["slope"], methaneFlux["r2"]])
                co2flux = fluxes[1]
            co2fluxData.append([idTag, co2flux["F_o"], co2flux["slope"], co2flux["r2"]])

            """Extracting data of multiple variables measured by timestamps
            (e.g. CO2 concentration, H2O, etc)"""
            dataDF = pd.DataFrame({"timestamp": data["timestamp"], "pressure": data["chamber_p"], "temperature": data["chamber_t"], "co2": data["co2"], "h2o": data["h2o"], "ch4": data["ch4"]})
            dataDF["idTag"] = idTag
            byTimestamps.append(dataDF)
        else:
            interruptedIDtags.append(idTag)
    metadataColumns = ["idTag", "remark", "gasAnalyzer", "soilArea", "offset",
                       "chamberVolume", "gasAnalyzerVolume", "totalVolume",
                       "dateTime", "P_o", "T_o", "W_o"]
    metadataDF = pd.DataFrame(metadata, columns=metadataColumns)

    co2fluxColumns = ["idTag", "CO2flux", "CO2fluxSlope", "CO2flux_Rsquared"]
    co2fluxDF = pd.DataFrame(co2fluxData, columns=co2fluxColumns)
    
    methaneFluxColumns = ["idTag", "methaneFlux", "methaneFluxSlope",
                          "methaneFlux_Rsquared"]
    if len(methaneFluxData) > 0:
        methaneFluxDF = pd.DataFrame(methaneFluxData, columns=methaneFluxColumns)
        co2fluxDF = co2fluxDF.merge(methaneFluxDF, "outer", "idTag")

    byTimestampsDF = pd.concat(byTimestamps, ignore_index=True)
    return {"metadata": metadataDF, "fluxes": co2fluxDF, "byTimestamps": byTimestampsDF, "interruptedMeasurements": interruptedIDtags}


def recalculateVolume(df):
    """
    Recalculates the total volume for a measurement based on corrections to
    either the collar offset or collar diameter. This function assumes that
    newer, more accurate measurements for collar offset or soil area (collar
    diameter) have already been entered into the dataframe.

    Parameters
    ----------
    df : Pandas dataframe
        Dataframe where each row is an observation whose total volume should be
        recalculated and whose offset and soilArea columns have already been
        updated with new measurements.

    Returns
    -------
    The same dataframe where the total volumes are recalculated
    """
    df.totalVolume = (df.soilArea * df.offset) + df.chamberVolume + df.gasAnalyzerVolume
    return df


def recalculateFlux(df, gas):
    """
    Takes a dataframe where each row is a specific measurement whose flux needs
    to be recalculated and then recalculates the flux based on new measurements
    for volume (e.g. diameter and collar offset)

    Parameters
    ----------
    df : Pandas dataframe
        Dataframe where each row is an observation whose flux needs to be
        recalculated.
    gas : str
        The gas species whose flux is to be recalculated.

    Returns
    -------
    The same dataframe with new flux values.
    """
    if gas == "CO2":
        fluxColumn = "CO2flux"
        slopeColumn = "CO2fluxSlope"
    elif gas == "methane":
        fluxColumn = "methaneFlux"
        slopeColumn = "methaneFluxSlope"
    kelvin = df.T_o + 273.15
    R = 8.31446261815324
    dryFraction = 1 - (df.W_o/1000)
    df[fluxColumn] = (df[slopeColumn] * df.P_o * df.totalVolume * dryFraction * 10)/(R * kelvin * df.soilArea)
    return df


def plotAndCollar(df):
    """
    Takes either a dataframe of flux data or a dataframe of metadata (though I
    intend to use this for the dataframe of metadata) and extracts the metadata
    on plot (plot type and plot number) and collar for the flux measurement
    from a measurement's idTag. This function assumes that the idTag is
    formatted as
    plottypePlotnumberCollar, e.g.
    Grass15A

    Parameters
    ----------
    df : Pandas dataframe
        Dataframe containing either flux data or metadata. Dataframe must have
        a column called idTag.

    Returns
    -------
    The same dataframe with new columns containing plot type, plot number, and
    collar
    """
    df["plotType"] = df["idTag"].str.extract(r"^([a-zA-Z]+)")
    df["plotNumber"] = df["idTag"].str.extract(r"^[a-zA-Z]+([0-9]{1,2})")
    df["collar"] = df["idTag"].str.extract(r"^[a-zA-Z]+[0-9]{1,2}([a-zA-Z])")

    df["plotType"] = df["plotType"].str.capitalize()
    df["collar"] = df["collar"].str.upper()
    return df


def correctTimestamps(df):
    """
    To be used as the argument in a DataFrame.groupby().apply() in which the dataframe
    is grouped by either idTag or plot type, plot number, and collar, so each
    group is an individual observation. Checks the minimum timestamp and sets
    the timestamps so that they start at 1 s.
    
    Timestamps can either start at 0 s or 1 s. For an observation period of
    120 s, if it starts at 0 s, then it records 120 timestamps including 119 s.
    If the observation period starts at 1 s, then it still records 120
    timestamps with the final one being 120 s. This function shifts the
    timestamps so that they all start at 1 s

    Parameters
    ----------
    df : Grouped Pandas dataframe
        Dataframe grouped by each observation.

    Returns
    -------
    The same dataframe but with the timestamps shifted if they originally
    started as 0 s.
    """
    minTimestamp = df.timestamp.min()
    if minTimestamp == 0:
        df.timestamp = df.timestamp + 1
    return df


def linearRegressionSlope(df, gas, deadband=25):
    """
    To be used in a DataFrame.groupby().apply() in which the dataframe is grouped by
    an individual observation.
    
    For each observation, performs a linear regression on either methane or
    carbon dioxide concentrations to calculate the rate of change in
    concentration, which will then be used to calculate flux. The resulting
    linear regression flux will be compared against the flux calculated from
    an exponential regression. During the winter of 2026-2027, I noticed that
    fluxes from linear regressions can be better than from exponential
    regressions, so this will be one way to recalculate flux.

    Parameters
    ----------
    df : Grouped Pandas dataframe
        Dataframe grouped by individual observations.
    gas : str
        The gas whose concentrations I will do linear regression with. Either
        'co2' or 'ch4', exactly how it's written in the original json file
        from the Smart Chamber.
    deadband : int or float, optional
        The initial amount of time whose data I will ignore. The default is 25.

    Returns
    -------
    A dataframe with the slope from the linear regression and the R-squared
    """
    df = df.loc[df.timestamp > deadband]
    regression = linregress(df.timestamp, df[gas])
    R2 = regression.rvalue ** 2
    slopeColumn = "{0}LinearSlope".format(gas)
    R2column = "{0}LinearR2".format(gas)
    results = pd.DataFrame({slopeColumn: [regression.slope], R2column: [R2]})
    return results


unitsMetadata1 = [["Units are as follows"],
                  ["- CO2flux: micromole CO2 per square meter per second"],
                  ["- CO2fluxSlope: ppm CO2 in dry air (or micromole CO2 per mole dry air) per second"],
                  ["- methaneFlux: nanomole CH4 per square meter per second"],
                  ["- methaneFluxSlope: ppb CH4 in dry air (or nanomole CH4 per mole dry air) per second"],
                  ["- soilArea: cm squared"],
                  ["- collar offset: cm"],
                  ["- volumes (chamber, gas analyzer, and total): cm cubed"],
                  ["- initial pressure (P_o): kPa"],
                  ["- initial temperature (T_o): Celsius"],
                  ["- initial fraction of water vapor in air (W_o): mmol water vapor per mole air (total air, not dry air)"],
                  ["- dateTime: date and time written as yyyy-mm-dd HH:MM:SS where hour (HH) is written out of 24 hours rather than as AM or PM"]
                  ]


def exportCleanData(path, df, readMe):
    """
    Exports an Excel file of the cleaned flux data.

    Parameters
    ----------
    path : path-like object
        The file path for the data once the data is exported.
    df : Pandas dataframe
        Dataframe containing the cleaned flux data.
    readMe : list of string
        A list of string that will be the ReadMe tab in the output Excel file.

    Returns
    -------
    None
    """
    if os.path.exists(path) is False:
        wb = openpyxl.Workbook()
        readMeTab = wb.active
        readMeTab.title = "ReadMe"
        for line in readMe:
            readMeTab.append(line)
        data = wb.create_sheet("Data")
        data.append(df.columns.tolist())
        dataList = df.to_numpy().tolist()
        for line in dataList:
            data.append(line)
        wb.save(path)
        print("File saved")
    else:
        print("File already exists")
    return
