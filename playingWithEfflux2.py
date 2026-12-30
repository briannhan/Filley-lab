# -*- coding: utf-8 -*-
"""
Created on Sat Nov 28 16:52:52 2026

@author: brian

I want to attempt to calculate flux myself using either an exponential or a
linear regression. I have previously compared fluxes as calculated by the
smart chamber vs Soil Flux Pro from flux data measured on October 5, 2026.
It seems like the fluxes calculated by Soil Flux Pro that day tended to be
higher than the fluxes calculated by the Smart Chamber. The name that Soil Flux
Pro assigned to these flux values are something like 'FCO2_DRY', so this
indicates that Soil Flux Pro might have calculated dry fluxes rather than
fluxes that also include water vapor. Dry fluxes tend to be higher because
water vapor isn't included as part of the total air.

This time, I will play with flux data measured on November 16, 2026. I will
attempt to do exponential regressions with the data from this date, which will
give me the slopes (rate of change in concentration). I will compare the slopes
that I calculated with the slopes that the Smart Chamber calculated. If the
slopes that I calculated are similar but slightly higher than the slopes that
the Smart Chamber calculated, then this indicate that the Smart Chamber already
included water back in when it calculated slope.
"""
import os
from pathlib import Path
import pandas as pd
import scipy
import json
from math import e

repository = Path(os.getcwd())
dataFolder = repository/"Data"
soilEffluxFolder = dataFolder/"Input"/"Soil gas efflux"
novemberFolder = soilEffluxFolder/"2026"/"November"
novemberCleanFolder = novemberFolder/"Clean"

november16cleanPath = novemberCleanFolder/"November 16, 2026 fluxes.xlsx"
november16clean = pd.read_excel(november16cleanPath, "Data")

november16rawPath = novemberFolder/"20261116_Kessler.json"
november16file = open(november16rawPath, "r")
november16json = json.load(november16file)
november16file.close()
# %%
"""Parsing the raw data"""

"""Finding the measurements that I decided to keep in the cleaned dataset."""
observationsKeep = november16clean.idTag.tolist()
november16datasets = november16json["datasets"]
rawKeep = []
for observation in november16datasets:
    name = list(observation.keys())[0]
    if name in observationsKeep:
        rawKeep.append(observation)

"""Parsing the raw data. For each observation, I will store (1) its flux
exponential regression parameters and (2) data measured for each timestamp of
the observation period."""
overallParameters = []
byTimestamps = []
for observation in rawKeep:
    idTag = list(observation.keys())[0]
    idTagDict = observation[idTag]
    repsDict = idTagDict["reps"]
    rep1dict = repsDict["REP_1"]
    data = rep1dict["data"]
    dataDF = pd.DataFrame({"timestamp": data["timestamp"], "pressure": data["chamber_p"], "temperature": data["chamber_t"], "co2": data["co2"], "h2o": data["h2o"]})
    dataDF["idTag"] = idTag
    byTimestamps.append(dataDF)

    footer = rep1dict["footer"]
    fluxesDict = footer["fluxes"]
    co2fluxDict = fluxesDict[1]
    parameters = [idTag, footer["P_o"], footer["T_o"], footer["W_o"],
                  co2fluxDict["F_o"], co2fluxDict["t_o"], co2fluxDict["C_o"],
                  co2fluxDict["a"], co2fluxDict["C_x"], co2fluxDict["r2"],
                  co2fluxDict["slope"]]
    overallParameters.append(parameters)
byTimestampsDF = pd.concat(byTimestamps)
overallParametersColumns = ["idTag", "P_o", "T_o", "W_o", "F_o", "t_o", "C_o",
                            "a", "C_x", "r2", "slope"]
overallParametersDF = pd.DataFrame(overallParameters, columns=overallParametersColumns)
# %%
"""My understanding of the exponential regression process is that it's a 2-step
process

1. Calculate C_o, P_o, T_o, and W_o by fitting the 1st 10 data points from the
smart chamber. C_o is then used in step 2
2. Do an exponential regression of dry CO2 vs time.

I will do the 1st step here, calculating C_o, P_o, T_o, and W_o from the 1st
data points for each observation.
"""
initialRegressions = []
for observation in observationsKeep:
    data = byTimestampsDF.loc[byTimestampsDF.idTag == observation]
    initialDF = data.query("(timestamp >= 1) & (timestamp <= 10)")
    # initialDF = data.iloc[:10]
    print(initialDF)
    timestamps = initialDF.timestamp.tolist()

    co2 = initialDF.co2.tolist()
    co2regress = scipy.stats.linregress(timestamps, co2)

    pressure = initialDF.pressure.tolist()
    pressureRegress = scipy.stats.linregress(timestamps, pressure)

    temperature = initialDF.temperature.tolist()
    temperatureRegress = scipy.stats.linregress(timestamps, temperature)

    h2o = initialDF.h2o.tolist()
    h2oRegress = scipy.stats.linregress(timestamps, h2o)
    initialRegressions.append([observation, co2regress.intercept,
                               pressureRegress.intercept,
                               temperatureRegress.intercept,
                               h2oRegress.intercept])
initialRegressionsColumns = ["idTag", "C_oRegress", "P_oRegress", "T_oRegress",
                             "W_oRegress"]
initialRegressionsDF = pd.DataFrame(initialRegressions, columns=initialRegressionsColumns)
"""So, for the most part, the initial values I calculated match the values
that the smart chamber calculated. There are some, slight mismatches. The
values are not perfectly identical. But at least from this, it seems like C_o
is calculated only with dry CO2. I'll go onto step 2 but I'll just use C_o that
the smart chamber calculated to ensure that I reach the same slope that the
smart chamber got to."""
# %%
"""Taking the C_o that the smart chamber calculated and doing an exponential
regression for each observation, producing the following parameters for each
observation
- C_x
- a
- t_0

Ok what's annoying is that with curve_fit(), the function you specify to do the
curve-fitting is supposed to only take the independent variable as a parameter
and then the parameters to fit as the remaining parameters. Technically, I only
need to fit C_x, a, and t_0 as C_0 had already been calculated. However, with
the way that curve_fit() works, I have to force it to fit C_0 as well. Which is
fucking annoying.
"""
C_o = 400


def exponentialRegression(timestamps, C_x, a, t_0):
    """
    To be used as the argument in curve_fit() to obtain parameters such as
    C_x and alpha to calculate the change in concentration over time.

    Parameters
    ----------
    timestamps : Pandas series or numpy array
        Individual timestamps for an observation period.
    C_x : float
        Asymptote of the regression.
    a : float
        Curvature of the fit.
    t_0 : float
        Time when C'(t_0) = C_0'.

    Returns
    -------
    None
    """
    dryCO2 = C_x + (C_o - C_x)*(e**(-a * (timestamps - t_0)))
    return dryCO2


"""I'm gonna do a loop where I will reset C_0 based on what the smart chamber
calculated for each observation."""
fittedParameters = []
for observation in observationsKeep:
    C_o = overallParametersDF.loc[overallParametersDF.idTag == observation, "C_o"].tolist()[0]
    # print(C_o)
    df = byTimestampsDF.loc[(byTimestampsDF.idTag == observation) & (byTimestampsDF.timestamp > 25)]
    x = df.timestamp
    y = df.co2
    fit = scipy.optimize.curve_fit(exponentialRegression, x, y)
    # fit = scipy.optimize.curve_fit(exponentialRegression, x, y, bounds=[[1, 0, -100], [1e5, 1, 100]])
    # print(observation)
    parameters = fit[0].tolist()
    parameters2 = [observation]
    parameters2.extend(parameters)
    fittedParameters.append(parameters2)
fittedParametersDF = pd.DataFrame(fittedParameters, columns=["idTag", "C_x", "a", "t_o"])

"""Well, the parameters C_x, a, and t_o that I calculated are so far off from
what the smart chamber calculated that, there's simply no way for me to
calculate the rate of change in concentration myself without relying on either
the smart chamber or soil flux pro, so there's absolutely no way for me to
calculate flux using an exponential regression myself."""
# %%
"""Now, I will perform linear regressions on the concentration-by-timestamps
data. I will then compare the results of my linear regressions with the linear
regressions by Soil Flux Pro to see how different they are."""
soilFluxProPath = novemberFolder/"November 16, 2026 - SoilFluxPro linear regressions.csv"
soilFluxProLinear = (pd.read_csv(soilFluxProPath)
                     .query("LABEL == @observationsKeep")
                     )

linearRegressionResults = []
for observation in observationsKeep:
    observationDF = byTimestampsDF.copy()
    observationDF = observationDF.loc[observationDF.idTag == observation]

    """Some observations go from 0 s to 119 s while others go from 1 s to 120
    seconds. I'm setting them so that they all start at 1 s, and then I'll only
    use data after the 1st 25 s, so starting at 26 s, for my linear regression.
    """
    if observationDF.timestamp.min() == 0:
        observationDF.timestamp = observationDF.timestamp + 1

    """Doing the regression"""
    observationDF = observationDF.query("timestamp > 25")
    regression = scipy.stats.linregress(observationDF.timestamp, observationDF.co2)
    R2 = regression.rvalue ** 2
    linearRegressionResults.append([observation, regression.slope, R2])
linearRegressionResultsDF = pd.DataFrame(linearRegressionResults, columns=["LABEL", "slope", "R2"])

linearRegressionCompare = linearRegressionResultsDF.merge(soilFluxProLinear, "inner", "LABEL")
linearRegressionCompare["slope - soilFluxProSlope"] = linearRegressionCompare.slope - linearRegressionCompare["FCO2_DRY LIN_dCdt"]
linearRegressionCompare["R2 - soilFluxProR2"] = linearRegressionCompare.R2 - linearRegressionCompare["FCO2_DRY LIN_R2"]

"""Except for grove 1C, there's extremely close correspondence between the
linear regressions that I performed and the one performed by Soil Flux Pro,
with slopes and R2 values differing by 10^-6 or 10^-7 between my regressions
and Soil Flux Pro's regressions. So I can very much do linear regressions on
my own instead of relying on Soil Flux Pro."""
