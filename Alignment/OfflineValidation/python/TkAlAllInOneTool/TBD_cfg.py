import json
import os

import FWCore.ParameterSet.Config as cms
import FWCore.PythonUtilities.LumiList as LumiList
from FWCore.ParameterSet.VarParsing import VarParsing
from Alignment.OfflineValidation.TkAlAllInOneTool.defaultInputFiles_cff import filesDefaultMC_DoubleMuonAlCa_string

###################################################################
# Define process
###################################################################
import Configuration.Geometry.defaultPhase2ConditionsEra_cff as _settings
_PH2_GLOBAL_TAG, _PH2_ERA = _settings.get_era_and_conditions(_settings.DEFAULT_VERSION)
process = cms.Process("TkAlignmentTwoBodyDecayValidation", _PH2_ERA)

###################################################################
# Argument parsing
###################################################################
options = VarParsing()
options.register("config", "", VarParsing.multiplicity.singleton, VarParsing.varType.string , "AllInOne config")
options.parseArguments()

###################################################################
# Read in AllInOne config in JSON format
###################################################################
if options.config == "":
    config = {"validation": {},
              "alignment": {}}
else:
    with open(options.config, "r") as configFile:
        config = json.load(configFile)

validation = config["validation"]

###################################################################
# Two-body decay hypotheses, by input track collection.
# Every value can be overridden from the AllInOne config.
###################################################################
_decayPresets = {
    "ALCARECOTkAlZMuMu":       dict(primaryMass = 91.1876, primaryWidth = 2.4952,  massMin = 70.,  massMax = 110., ptMax = 200., pzMax = 300.),
    "ALCARECOTkAlUpsilonMuMu": dict(primaryMass = 9.4603,  primaryWidth = 5.4e-5,  massMin = 8.5,  massMax = 10.5, ptMax = 50.,  pzMax = 100.),
    "ALCARECOTkAlJpsiMuMu":    dict(primaryMass = 3.0969,  primaryWidth = 9.26e-5, massMin = 2.6,  massMax = 3.6,  ptMax = 50.,  pzMax = 100.),
}
trackCollection = validation.get("trackcollection", "ALCARECOTkAlZMuMu")
_preset = next((v for k, v in _decayPresets.items() if trackCollection.startswith(k)), _decayPresets["ALCARECOTkAlZMuMu"])
decay = {key: validation.get(key, value) for key, value in _preset.items()}
daughterMass = validation.get("daughterMass", 0.105658)

###################################################################
# Read filenames from given TXT file
###################################################################
readFiles = []
if "dataset" in validation:
    with open(validation["dataset"], "r") as datafiles:
        for fileName in datafiles.readlines():
            readFiles.append(fileName.replace("\n", ""))
else:
    print(">>>>>>>>>> TBD_cfg.py: msg%-i: dataset not specified! Loading default MC simulation -> filesDefaultMC_DoubleMuonAlCa!")
    readFiles = [filesDefaultMC_DoubleMuonAlCa_string]

###################################################################
# Get good lumi section
###################################################################
goodLumiSecs = cms.untracked.VLuminosityBlockRange()
if "goodlumi" in validation:
    if os.path.isfile(validation["goodlumi"]):
        goodLumiSecs = cms.untracked.VLuminosityBlockRange(LumiList.LumiList(filename = validation["goodlumi"]).getCMSSWString().split(','))
    else:
        print("Does not exist: {}. Continue without good lumi section file.".format(validation["goodlumi"]))

###################################################################
# Define input source
###################################################################
process.source = cms.Source("PoolSource",
                            fileNames = cms.untracked.vstring(readFiles),
                            lumisToProcess = goodLumiSecs,
                            skipEvents = cms.untracked.uint32(0))

process.maxEvents = cms.untracked.PSet(input = cms.untracked.int32(validation.get("maxevents", 1)))

###################################################################
# Bookeeping
###################################################################
process.options = cms.untracked.PSet(
    wantSummary = cms.untracked.bool(False),
    Rethrow = cms.untracked.vstring("ProductNotFound"), # make this exception fatal
    fileMode  =  cms.untracked.string('NOMERGE'),       # no ordering needed, but calls endRun/beginRun etc. at file boundaries
)

###################################################################
# Messages
###################################################################
process.load("FWCore.MessageLogger.MessageLogger_cfi")
process.MessageLogger.cerr.FwkReport.reportEvery = 1000

###################################################################
# Standard includes
###################################################################
process.load("RecoVertex.BeamSpotProducer.BeamSpot_cff")
process.load("Configuration.StandardSequences.Services_cff")
process.load("Configuration.Geometry.GeometryExtendedRun4DefaultReco_cff")
process.load("Configuration.StandardSequences.MagneticField_cff")
process.load("TrackingTools.TransientTrack.TransientTrackBuilder_cfi")

###################################################################
# Two-body decay constraint for the final refit
# "none": no constraint, "momentum": momentum constraint, "full": track parameters constraint
###################################################################
constraintType = validation.get("TBDconstraint", "full")
momentumConstraint = None
if constraintType == "momentum":
    from RecoTracker.TrackProducer.TwoBodyDecayMomConstraintProducer_cff import TwoBodyDecayMomConstraint as _tbdMomConstraint
    process.TwoBodyDecayMomConstraint = _tbdMomConstraint.clone(
        src = "AlignmentTrackSelector",
        primaryMass = decay["primaryMass"],
        primaryWidth = decay["primaryWidth"],
        secondaryMass = daughterMass,
        chi2Cut = validation.get("TBDchi2Cut", 99999.),
        fixedMomentumError = validation.get("TBDrescaleError", 1.),
    )
    momentumConstraint = "TwoBodyDecayMomConstraint,momentum"
elif constraintType == "full":
    from RecoTracker.TrackProducer.TwoBodyDecayConstraintProducer_cff import TwoBodyDecayConstraint as _tbdConstraint
    process.TwoBodyDecayConstraint = _tbdConstraint.clone(
        src = "AlignmentTrackSelector",
        primaryMass = decay["primaryMass"],
        primaryWidth = decay["primaryWidth"],
        secondaryMass = daughterMass,
        chi2Cut = validation.get("TBDchi2Cut", 99999.),
        rescaleError = validation.get("TBDrescaleError", 1.),
        sigmaPositionCut = validation.get("TBDsigmaPositionCut", 0.5),
    )
    momentumConstraint = "TwoBodyDecayConstraint,trackParameters"
elif constraintType != "none":
    raise ValueError("Unknown TBDconstraint '{}': choose among 'none', 'momentum' and 'full'".format(constraintType))

###################################################################
# Track selection and refitting
###################################################################
import Alignment.CommonAlignment.tools.trackselectionRefitting as trackselRefit
process.seqTrackselRefit = trackselRefit.getSequence(process,
                                                     trackCollection,
                                                     TTRHBuilder = validation.get("tthrbuilder", "WithTrackAngle"),
                                                     usePixelQualityFlag = validation.get("usePixelQualityFlag", None),
                                                     openMassWindow = validation.get("openMassWindow", False),
                                                     cosmicsDecoMode = False,
                                                     cosmicsZeroTesla = False,
                                                     momentumConstraint = momentumConstraint,
                                                     cosmicTrackSplitting = False,
                                                     use_d0cut = True)

###################################################################
# Global Tag
###################################################################
process.load("Configuration.StandardSequences.FrontierConditions_GlobalTag_cff")
from Configuration.AlCa.GlobalTag import GlobalTag
process.GlobalTag = GlobalTag(process.GlobalTag, config["alignment"].get("globaltag", _PH2_GLOBAL_TAG))

###################################################################
# Load conditions if wished
###################################################################
if "conditions" in config["alignment"]:
    from CalibTracker.Configuration.Common.PoolDBESSource_cfi import poolDBESSource
    for condition in config["alignment"]["conditions"]:
        setattr(process, "conditionsIn{}".format(condition), poolDBESSource.clone(
            connect = cms.string(str(config["alignment"]["conditions"][condition]["connect"])),
            toGet = cms.VPSet(cms.PSet(record = cms.string(str(condition)),
                                       tag = cms.string(str(config["alignment"]["conditions"][condition]["tag"]))))
            )
        )
        setattr(process, "prefer_conditionsIn{}".format(condition), cms.ESPrefer("PoolDBESSource", "conditionsIn{}".format(condition)))

###################################################################
# Output file
###################################################################
process.TFileService = cms.Service("TFileService",
                                   fileName = cms.string("{}/TwoBodyDecayValidation.root".format(config.get("output", os.getcwd()))),
                                   closeFileFast = cms.untracked.bool(True))
print("Saving the output at %s" % process.TFileService.fileName.value())

###################################################################
# The analyzer: monitors every step of the refitting sequence
###################################################################
from Alignment.OfflineValidation.twoBodyDecayAnalyzer_cfi import twoBodyDecayAnalyzer as _twoBodyDecayAnalyzer
process.TwoBodyDecayAnalyzer = _twoBodyDecayAnalyzer.clone(
    trackCollections = cms.VPSet(
        cms.PSet(label = cms.string("alcareco"), src = cms.InputTag(trackCollection)),
        cms.PSet(label = cms.string("refit1"),   src = cms.InputTag("FirstTrackRefitter")),
        cms.PSet(label = cms.string("refit2"),   src = cms.InputTag("HitFilteredTracksTrackFitter")),
        cms.PSet(label = cms.string("final"),    src = cms.InputTag("FinalTrackRefitter"))
    ),
    daughterMass = daughterMass,
    massMin = decay["massMin"],
    massMax = decay["massMax"],
    ptMax = decay["ptMax"],
    pzMax = decay["pzMax"],
)

###################################################################
# Paths: the refitting sequence contains filters, the analyzer
# runs in an EndPath to monitor also the events they reject
###################################################################
process.p = cms.Path(process.seqTrackselRefit)
process.e = cms.EndPath(process.TwoBodyDecayAnalyzer)
