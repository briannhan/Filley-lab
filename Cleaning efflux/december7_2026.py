# -*- coding: utf-8 -*-
"""
Created on Wed Dec 30 16:56:24 2026

@author: brian

Cleans soil efflux data from December 7, 2026. This is the first time that I'm
implementing the change of increasing the observation period to 150 s in
grass plots for the winter. I neglected to keep this change for all grass
collars this time.
"""
import os
from pathlib import Path
import pandas as pd
import json
import effluxCleaning as ec

cwd = Path(os.getcwd())
repository = Path(os.path.dirname(cwd))
dataFolder = repository/"Data"
inputData = dataFolder/"Input"
soilEffluxData = inputData/"Soil gas efflux"
soilEfflux2026 = soilEffluxData/"2026"
december2026folder = soilEfflux2026/"December"
december7path = december2026folder/"20261207_Kessler.json"

december7file = open(december7path, "r")
december7json = json.load(december7file)
december7file.close()
# %%
december7results = ec.extractData(december7json)
december7metadata = december7results["metadata"]
december7fluxes = december7results["fluxes"]
december7byTimestamps = december7results["byTimestamps"]

# Doing linear regressions for CO2 fluxes
december7byTimestamps = (december7byTimestamps.groupby("idTag").apply(ec.correctTimestamps)
                         .reset_index(drop=False)
                         .drop(columns=["level_1"])
                         )
december7linear = december7byTimestamps.groupby("idTag").apply(ec.linearRegressionSlope, ("co2"))
"""Funny how both the exponential and linear regressions for Grass 13 collar A
have R2 values of 0.82-0.83. Looking at the observation in Soil Flux Pro, it's
so noisy, and the rate of change in concentration is hella low. I also
neglected to lengthen the observation period for this collar, which could help
explain the poor regression fits. Oh well, we just have to live with this.
Don't think that it's worth dropping this collar since the errors look like
they're kinda normally distributed around the regression lines, so the
regressions are good, it's just that there's not enough data to ensure higher
R2 values."""
december7fluxes = december7fluxes.merge(december7linear, "inner", "idTag")
december7fluxes["linearR2 - exponentialR2"] = december7fluxes.co2LinearR2 - december7fluxes.CO2flux_Rsquared
december7fluxes.loc[december7fluxes["linearR2 - exponentialR2"] > 0.01, "CO2regression"] = "Linear"
december7fluxes.loc[december7fluxes["linearR2 - exponentialR2"] <= 0.01, "CO2regression"] = "Exponential"

"""Recalculating fluxes for observations where linear regression outperformed
exponential regression"""
december7fluxes = (december7fluxes.drop(columns=["linearR2 - exponentialR2"])
                   .merge(december7metadata, "inner", "idTag")
                   )
december7linear = december7fluxes.query("CO2regression == 'Linear'")
december7linear["CO2fluxSlope"] = december7linear.co2LinearSlope
december7linear["CO2flux_Rsquared"] = december7linear.co2LinearR2
december7linear = ec.recalculateFlux(december7linear, "CO2")
december7fluxes = december7fluxes.query("CO2regression == 'Exponential'")
december7fluxes = (pd.concat([december7fluxes, december7linear],
                             ignore_index=True)
                   .drop(columns=["co2LinearSlope", "co2LinearR2"])
                   )
# %%
# Exporting the cleaned data
n = [["This file contains CO2 & methane efflux data measured on Monday December 7, 2026"],
     ["Starting this day, I implemented a change in which I increase the"],
     ["observation period for grass collars from 120 s to 150 s for the winter."],
     ["CO2 fluxes in grass plots have been incredibly low, resulting in the rate"],
     ["of change in CO2 concentration being fairly small, leading to poorer"],
     ["regression fits compared to before the winter. I implemented this change"],
     ["for most grass collars although I forgot to do the same for some of"],
     ["the grass collars, meaning that there are still a few grass collars."],
     ["whose observation period this day was only 120 s."],
     [""]
     ]
n.extend(ec.unitsMetadata1)

exportPath = december2026folder/"Clean"/"December 7, 2026 fluxes.xlsx"
ec.exportCleanData(exportPath, december7fluxes, n)
