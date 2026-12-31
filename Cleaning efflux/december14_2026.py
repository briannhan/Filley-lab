# -*- coding: utf-8 -*-
"""
Created on Wed Dec 30 18:07:36 2026

@author: brian

Took fluxes a bit later than usual this day due to the gate being locked when
I got there. I believe that this day I set the observation period for every
grass collar to be 150 s. If I remember right, I also accidentally set the
observation period for some of the tree collars to be 150 s too, although this
isn't really a problem since it doesn't deteriorate regression fits per se
(measured in R2)
"""
import os
from pathlib import Path
import pandas as pd
import json
import effluxCleaning as ec

cwd = Path(os.getcwd())
repository = Path(os.path.dirname(cwd))
decemberFolder = repository/"Data"/"Input"/"Soil gas efflux"/"2026"/"December"
decemberClean = decemberFolder/"Clean"
december14path = decemberFolder/"20261214_Kessler.json"

december14file = open(december14path, "r")
december14json = json.load(december14file)
december14file.close()
# %%
december14results = ec.extractData(december14json)
december14metadata = december14results["metadata"]
december14fluxes = december14results["fluxes"]
december14byTimestamps = december14results["byTimestamps"]



# Doing linear regressions
december14byTimestamps = (december14byTimestamps.groupby("idTag").apply(ec.correctTimestamps)
                          .reset_index(drop=False)
                          .drop(columns=["level_1"])
                          )
december14linear = (december14byTimestamps.groupby("idTag").apply(ec.linearRegressionSlope, ("co2"))
                    .reset_index(drop=False)
                    .drop(columns=["level_1"])
                    )
"""Both the linear and exponential regressions for CO2 for Grove 2 collar B
are hella bad (0.53 for linear and 0.69 for exponential). I'm just going to
drop Grove2B."""
december14fluxes = (december14fluxes.merge(december14linear, "inner", "idTag")
                    .query("idTag != 'Grove2B'")
                    )
december14fluxes["linearR2 - exponentialR2"] = december14fluxes.co2LinearR2 - december14fluxes.CO2flux_Rsquared
december14fluxes.loc[december14fluxes["linearR2 - exponentialR2"] > 0.01, "CO2regression"] = "Linear"
december14fluxes.loc[december14fluxes["linearR2 - exponentialR2"] <= 0.01, "CO2regression"] = "Exponential"

"""Recalculating flux for collars where linear regression outperformed the
exponential regression"""
# Adding plot type and collar information
december14metadata = ec.plotAndCollar(december14metadata)
december14fluxes = december14fluxes.merge(december14metadata, "inner", "idTag")

december14linear = december14fluxes.query("CO2regression == 'Linear'")
december14linear.CO2fluxSlope = december14linear.co2LinearSlope
december14linear.CO2flux_Rsquared = december14linear.co2LinearR2
december14linear = ec.recalculateFlux(december14linear, "CO2")
december14fluxes = december14fluxes.query("CO2regression == 'Exponential'")
december14fluxes = (pd.concat([december14fluxes, december14linear],
                              ignore_index=True)
                    .drop(columns=["linearR2 - exponentialR2", "co2LinearR2",
                                   "co2LinearSlope"])
                    )
# %%
# Preparing the data for export
n = [["This is CO2 and methane flux data measured on Monday December 14, 2026"],
     ["using the 7810. We managed to set the observation period for every grass"],
     ["collar to be 150 s, although I believe that I also accidentally did the"],
     ["same for a couple tree collars. This shouldn't be a problem since it"],
     ["shouldn't make the fits poor. Also, we started the measurement process"],
     ["at 9:30 AM today, about 1 - 1.5 hours later than when we usually start,"],
     ["due to the gate being locked when we got there. This might have increased"],
     ["the fluxes a bit due to temperatures being slightly when we start them."],
     [""],
     ["For Grass 16 collar C, we redid it because the cord got stuck in the"],
     ["chamber when the chamber closed for the 1st measurement. I also dropped"],
     ["the measurement for grove 2 collar B because the concentration data"],
     ["looked pretty bad and I didn't catch it in the field."]
     ]
n.extend(ec.unitsMetadata1)
exportPath = decemberClean/"December 14, 2026 fluxes.xlsx"
ec.exportCleanData(exportPath, december14fluxes, n)
