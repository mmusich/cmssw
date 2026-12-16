# Two-body decay (TBD) validation

## General info
```
validations:
    TBD:
        <step_type>:
            <step_name>:
                <options>
```

The TBD validation monitors the kinematics of a two-body decay (by default Z→μμ) along the steps of the
alignment track refitting sequence (`Alignment/CommonAlignment/python/tools/trackselectionRefitting.py`),
optionally with a two-body decay constraint in the final refit.
It runs in 2 possible types of steps:
 - single (`TwoBodyDecayAnalyzer` run by `TBD_cfg.py`)
 - (optional) merge (`TBDmerge` executable, overlay of the singles)

Step name is an arbitrary string which will be used as a reference for consequent steps.
Merge jobs will only start when all the corresponding single jobs are done.

## Single TBD jobs
The `TwoBodyDecayAnalyzer` selects, in each of the monitored track collections, the opposite-charge track pair
with the largest scalar p<sub>T</sub> sum, and fills one directory per collection:
 - `alcareco`: input track collection;
 - `refit1`: `FirstTrackRefitter`;
 - `refit2`: `HitFilteredTracksTrackFitter`;
 - `final`: `FinalTrackRefitter` (after the `AlignmentTrackSelector` and the optional TBD constraint).

For each collection, the di-track kinematics (mass, p<sub>T</sub>, p<sub>z</sub>, η, φ), the daughter kinematics and
impact parameters w.r.t. the beam spot, and the result of a Kalman vertex fit of the pair (with the kinematics
recomputed at the fitted vertex) are monitored. The analyzer runs in an `EndPath`, so that the collections upstream
of the track selection filters are monitored for all events.

Single jobs can be specified per run (IoV as well). In case of MC, IoV is specified to arbitrary 1.

Variable | Default value | Explanation/Options
-------- | ------------- | --------------------
IOV | None | List of IOVs/runs defined by integer value, or path to a txt file with one IOV per line. IOV 1 is reserved for MC.
alignments | None | List of alignments. Will create separate directory for each.
dataset | See defaultInputFiles_cff.py | Path to txt file containing list of datasets to be used. If file is missing at EOS or is corrupted - job will eventually fail (most common issue).
goodlumi | cms.untracked.VLuminosityBlockRange() | Path to json file containing lumi information about selected IoV - must contain list of runs under particular IoV with lumiblock info. Format: `IOV_Vali_{}.json`
maxevents | 1 | Maximum number of events before cmsRun terminates.
trackcollection | "ALCARECOTkAlZMuMu" | Input track collection: "ALCARECOTkAlZMuMu", "ALCARECOTkAlUpsilonMuMu", "ALCARECOTkAlJpsiMuMu" (and variants known to `trackselectionRefitting.py`). It defines the default decay hypothesis and histogram ranges.
tthrbuilder | "WithTrackAngle" | Specify TTRH Builder.
usePixelQualityFlag | None | Pixel quality flag in the hit filter (default: on only with templates).
openMassWindow | False | Do not apply the invariant mass window of the `AlignmentTrackSelector`.
TBDconstraint | "full" | Two-body decay constraint in the final refit: "full" (track parameters), "momentum" or "none".
primaryMass | from `trackcollection` | Mass of the mother particle used in the constraint [GeV].
primaryWidth | from `trackcollection` | Width of the mother particle used in the constraint [GeV].
daughterMass | 0.105658 | Mass of the daughters [GeV].
TBDchi2Cut | 99999. | Cut on the χ<sup>2</sup> of the two-body decay fit.
TBDrescaleError | 1. | Error on the constraint (`rescaleError` for "full", `fixedMomentumError` for "momentum").
TBDsigmaPositionCut | 0.5 | Matching of measured and estimated states ("full" constraint only).
massMin, massMax | from `trackcollection` | Range of the invariant mass histograms [GeV].
ptMax, pzMax | from `trackcollection` | Range of the p<sub>T</sub> and p<sub>z</sub> histograms [GeV].

## Merge TBD job
Its name does not need to match single job names, but option `singles` must list all single jobs to be merged.
A merge job is created for every IOV common to all the listed singles.
If more than one single is listed, the single name is appended to the legend entry of each alignment.
The plots are saved in the output directory of the merge job.

Variable | Default value | Explanation/Options
-------- | ------------- | --------------------
singles | None | List of strings matching single job names to be merged in one plot.
customrighttitle | "" | Top right title. Reserved word "IOV" will be replaced for given IOV/run in the list.
normalize | true | Normalize the histograms to unit area (profiles are never normalized).

The global plotting style can be set via `style: TBD: merge:` (`Rlabel` overrides `customrighttitle`).

## Example
```
validations:
    TBD:
        single:
            ZmumuFull:
                IOV:
                - 1
                alignments:
                - alignmentA
                - alignmentB
                trackcollection: ALCARECOTkAlZMuMu
                TBDconstraint: full
                maxevents: 100000
        merge:
            ZmumuFull:
                singles:
                - ZmumuFull
                customrighttitle: "IOV"
```
