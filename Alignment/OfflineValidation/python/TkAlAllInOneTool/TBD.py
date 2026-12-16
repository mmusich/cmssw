import copy
import os

def TBD(config, validationDir):
    """Prepares the jobs of the two-body decay (TBD) validation:
     - single: TwoBodyDecayAnalyzer run by TBD_cfg.py, per single, alignment and IOV
     - merge (optional): TBDmerge overlay of the singles, per IOV
    """
    ##List with all jobs
    jobs = []
    tbdType = "single"

    ##Bookkeeping of single jobs: (singleName, alignment, IOV) -> job
    singleJobs = {}

    ##Start with single TBD jobs
    if not tbdType in config["validations"]["TBD"]:
        raise Exception("No 'single' key word in config for TBD")

    for singleName in config["validations"]["TBD"][tbdType]:
        singleConfig = config["validations"]["TBD"][tbdType][singleName]
        aux_IOV = singleConfig["IOV"]
        if not isinstance(aux_IOV, list) and aux_IOV.endswith(".txt"):
            singleConfig["IOV"] = []
            with open(aux_IOV, 'r') as IOVfile:
                for line in IOVfile.readlines():
                    if len(line.strip()) != 0: singleConfig["IOV"].append(int(line))

        for IOV in singleConfig["IOV"]:
            for alignment in singleConfig["alignments"]:
                ##Work directory for each IOV
                workDir = "{}/TBD/{}/{}/{}/{}".format(validationDir, tbdType, singleName, alignment, IOV)

                ##Write local config
                local = {}
                local["output"] = "{}/{}/TBD/{}/{}/{}/{}".format(config["LFS"], config["name"], tbdType, alignment, singleName, IOV)
                local["alignment"] = copy.deepcopy(config["alignments"][alignment])
                local["alignment"]["name"] = alignment
                local["validation"] = copy.deepcopy(singleConfig)
                local["validation"].pop("alignments")
                local["validation"]["IOV"] = IOV
                if "dataset" in local["validation"]:
                    local["validation"]["dataset"] = local["validation"]["dataset"].format(IOV)
                if "goodlumi" in local["validation"]:
                    local["validation"]["goodlumi"] = local["validation"]["goodlumi"].format(IOV)

                ##Write job info
                job = {
                    "name": "TBD_{}_{}_{}_{}".format(tbdType, alignment, singleName, IOV),
                    "dir": workDir,
                    "exe": "cmsRun",
                    "cms-config": "{}/src/Alignment/OfflineValidation/python/TkAlAllInOneTool/TBD_cfg.py".format(os.environ["CMSSW_BASE"]),
                    "run-mode": "Condor",
                    "dependencies": [],
                    "config": local,
                }

                singleJobs[(singleName, alignment, IOV)] = job
                jobs.append(job)

    ##Do merge TBD if wished
    if "merge" in config["validations"]["TBD"]:
        tbdType = "merge"

        ##Loop over all merge jobs/IOVs which are wished
        for mergeName in config["validations"]["TBD"][tbdType]:
            mergeConfig = config["validations"]["TBD"][tbdType][mergeName]
            singles = mergeConfig["singles"]
            for singleName in singles:
                if not singleName in config["validations"]["TBD"]["single"]:
                    raise Exception("TBD merge '{}' refers to unknown single '{}'".format(mergeName, singleName))

            ##IOVs common to all the singles to be merged
            IOVs = sorted(set.intersection(*[set(config["validations"]["TBD"]["single"][s]["IOV"]) for s in singles]))

            for IOV in IOVs:
                ##Work directory for each IOV
                workDir = "{}/TBD/{}/{}/{}".format(validationDir, tbdType, mergeName, IOV)

                ##Write job info
                local = {}
                local["alignments"] = {}
                local["validation"] = copy.deepcopy(mergeConfig)
                local["validation"]["IOV"] = IOV
                if "customrighttitle" in local["validation"]:
                    local["validation"]["customrighttitle"] = local["validation"]["customrighttitle"].replace("IOV", str(IOV))
                local["output"] = "{}/{}/TBD/{}/{}/{}".format(config["LFS"], config["name"], tbdType, mergeName, IOV)

                ##Add global plotting options
                if "style" in config and "TBD" in config["style"] and tbdType in config["style"]["TBD"]:
                    local["style"] = copy.deepcopy(config["style"]["TBD"][tbdType])

                job = {
                    "name": "TBD_{}_{}_{}".format(tbdType, mergeName, IOV),
                    "dir": workDir,
                    "exe": "TBDmerge",
                    "run-mode": "Condor",
                    "dependencies": [],
                    "config": local,
                }

                ##Append the matching single jobs; if the same alignment appears in several singles,
                ##the single name is added to the entry name and legend
                for singleName in singles:
                    for alignment in config["validations"]["TBD"]["single"][singleName]["alignments"]:
                        singleJob = singleJobs[(singleName, alignment, IOV)]
                        entry = copy.deepcopy(config["alignments"][alignment])
                        entryName = alignment
                        if len(singles) > 1:
                            entryName = "{}_{}".format(singleName, alignment)
                            entry["title"] = "{} ({})".format(entry.get("title", alignment), singleName)
                        entry["file"] = singleJob["config"]["output"]
                        local["alignments"][entryName] = entry
                        job["dependencies"].append(singleJob["name"])

                jobs.append(job)

    if "trends" in config["validations"]["TBD"]:
        print("[WARNING] TBD trends are not implemented yet. Nothing to do here...")

    return jobs
