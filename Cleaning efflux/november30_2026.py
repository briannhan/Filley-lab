# -*- coding: utf-8 -*-
"""
Created on Wed Dec 30 11:28:28 2026

@author: brian

Cleans soil efflux data from November 30, 2026
"""
import os
from pathlib import Path
import pandas as pd
import json
import effluxCleaning as ec

cwd = Path(os.getcwd())
repository = Path(os.path.dirname(cwd))
dataFolder = repository/"Data"
inputFolder = dataFolder/"Input"
soilGasEffluxData = inputFolder/"Soil gas efflux"
soilGasEfflux2026 = soilGasEffluxData/"2026"
november2026folder = soilGasEfflux2026/"November"
november2026cleanFolder = november2026folder/"Clean"

november30path = november2026folder/"20261130_Kessler.json"
november30json = open(november30path, "r")
november30dict = json.load(november30json)
november30json.close()
# %%
november30results = ec.extractData(november30dict)
"""If I remember right, this was the day when I reinstalled one of the collars
for grass 13 so I'm missing the observation for Grass 13 collar B here."""
november30metadata = november30results["metadata"]
november30fluxes = november30results["fluxes"]
november30byTimestamps = november30results["byTimestamps"]

november30metadata = ec.plotAndCollar(november30metadata)

"""Now, I'm going to do linear regressions to calculate CO2 fluxes again and
compare them to the exponential regressions."""
november30byTimestamps = (november30byTimestamps.groupby("idTag").apply(ec.correctTimestamps)
                          .reset_index(drop=False)
                          .drop(columns=["level_1"])
                          )
november30linearCO2 = (november30byTimestamps.groupby("idTag").apply(ec.linearRegressionSlope, ("co2"))
                       .reset_index(drop=False)
                       .drop(columns=["level_1"])
                       )
november30fluxes = november30fluxes.merge(november30linearCO2, "inner", "idTag")
november30fluxes.loc[november30fluxes.CO2flux_Rsquared < november30fluxes.co2LinearR2, "CO2regressionToUse"] = "Linear"
november30fluxes.loc[november30fluxes.CO2flux_Rsquared > november30fluxes.co2LinearR2, "CO2regressionToUse"] = "Exponential"

"""There are a handful of measurements where the linear regression performs
better. I will isolate these and recalculate flux for them."""
november30fluxes = november30fluxes.merge(november30metadata, "inner", "idTag")
november30linearBetter = november30fluxes.query("CO2regressionToUse == 'Linear'")
november30linearBetter.CO2fluxSlope = november30linearBetter.co2LinearSlope
november30linearBetter.CO2flux_Rsquared = november30linearBetter.co2LinearR2
november30linearBetter = (ec.recalculateFlux(november30linearBetter, "CO2")
                          .drop(columns=["co2LinearSlope", "co2LinearR2"])
                          )
november30fluxes = (november30fluxes.query("CO2regressionToUse == 'Exponential'")
                    .drop(columns=["co2LinearSlope", "co2LinearR2"])
                    )
november30fluxes = pd.concat([november30fluxes, november30linearBetter],
                             ignore_index=True)
# %%
"""Preparing an Excel file to export"""
n = [["This file contains CO2 & methane soil efflux data measured on Monday"],
     ["November 30, 2026. The 7810 was used this day so both CO2 and methane"],
     ["fluxes were available. CO2 fluxes have been dropping in magnitude and"],
     ["associated with this is a decrease in how well the exponential regressions fit"],
     ["the CO2 concentration data. In certain cases, the linear regression"],
     ["can outperform the exponential regressions (in terms of R-squared values),"],
     ["indicating that linear regressions can be better for calculating flux"],
     ["than exponential regressions under low flux conditions. As a result,"],
     ["I have recalculated CO2 fluxes for a handful of these observations using"],
     ["linear regressions."],
     [""]
     ]

n.extend(ec.unitsMetadata1)
exportPath = november2026cleanFolder/"November 30, 2026 fluxes.xlsx"
ec.exportCleanData(exportPath, november30fluxes, n)
