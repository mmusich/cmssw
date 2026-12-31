#!/usr/bin/env python3
"""Unit tests of hltPhase2ConfigFromDB.py.

The script is run as a user would, on a synthetic menu served by a local stand-in
for the HLT configuration service, and writes to a temporary CMSSW area.  The tests
therefore need neither network, nor credentials, nor a real menu.  tsgauth is always
replaced by a stub, since it is not part of the CMSSW externals.
"""

import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hltPhase2ConfigFromDB.py")

TSGAUTH_STUB = """
class oidcauth:
    class AuthBase:
        pass
    class DeviceAuth(AuthBase):
        def __init__(self, client):
            pass
        def headers(self):
            return {}
"""

# a full cmsDriver job around a small menu, as returned by the service
MENU = """
import FWCore.ParameterSet.Config as cms
process = cms.Process("HLTX")
process.source = cms.Source("PoolSource", fileNames = cms.untracked.vstring("file:in.root"))
process.maxEvents.input = 10
process.GlobalTag = cms.ESSource("PoolDBESSource", globaltag = cms.string("TEST"))
process.mix = cms.EDProducer("MixingModule")
process.output = cms.OutputModule("PoolOutputModule", fileName = cms.untracked.string("out.root"))

process.hltPSet = cms.PSet(value = cms.int32(1))
process.hltESPA = cms.ESProducer("ESProducerA", ComponentName = cms.string("hltESPA"))
process.hltESPB = cms.ESProducer("ESProducerB", ComponentName = cms.string("hltESPB"))
process.PyTorchService = cms.Service("PyTorchService")
process.hltA = cms.EDProducer("ProducerA", threshold = cms.double(2.5), pset = cms.PSet(refToPSet_ = cms.string("hltPSet")))
process.hltB = cms.EDFilter("FilterB", src = cms.InputTag("hltA"))
process.hltC = cms.EDFilter("FilterC")
process.hltD = cms.EDFilter("FilterD")
process.hltInTask = cms.EDProducer("ProducerInTask")
process.hltAlias = cms.EDAlias(hltA = cms.VPSet(cms.PSet(type = cms.string("T"))))
process.hltBool = cms.EDFilter("HLTBool", result = cms.bool(False))

process.HLTTask = cms.Task(process.hltInTask, process.hltESPA)
process.HLTInnerSequence = cms.Sequence(process.hltA)
process.HLTOuterSequence = cms.Sequence(process.HLTInnerSequence + process.hltB, process.HLTTask)

process.HLT_Two = cms.Path(process.HLTOuterSequence + ~process.hltC)
process.HLT_One = cms.Path(process.HLTInnerSequence + cms.ignore(process.hltD))
process.HLTriggerFinalPath = cms.Path(process.hltBool)
process.output_step = cms.EndPath(process.output)
process.schedule = cms.Schedule(process.HLT_Two, process.HLT_One, process.HLTriggerFinalPath, process.output_step)
"""

EXPECTED_FILES = {
    "eventsetup/hltESPA_cfi.py", "eventsetup/hltESPB_cfi.py",
    "modules/hltA_cfi.py", "modules/hltAlias_cfi.py", "modules/hltB_cfi.py", "modules/hltBool_cfi.py",
    "modules/hltC_cfi.py", "modules/hltD_cfi.py", "modules/hltInTask_cfi.py",
    "paths/HLT_One_cfi.py", "paths/HLT_Two_cfi.py", "paths/HLTriggerFinalPath_cfi.py",
    "psets/hltPSet_cfi.py",
    "sequences/HLTInnerSequence_cfi.py", "sequences/HLTOuterSequence_cfi.py",
    "services/PyTorchService_cfi.py",
    "tasks/HLTTask_cfi.py",
}

# what is in HLT_75e33 before running the script
OLD_FILES = {
    "HLT_75e33_cff.py": "# old top-level file\n",
    "HLT_75e33/modules/hltA_cfi.py": "# old hltA\n",
    "HLT_75e33/modules/hltNotInMenu_cfi.py": "# used by another menu\n",
    "HLT_75e33/test/README.md": "not a configuration\n",
}

# prints the content of <python directory>/<name>_cff.py
LOADER = """
import importlib, json, sys
import HLTrigger.Configuration as package
package.__path__ = [sys.argv[1]] + list(package.__path__)
f = importlib.import_module("HLTrigger.Configuration." + sys.argv[2] + "_cff").fragment
json.dump({
    "schedule": [p.label_() for p in f.schedule_()],
    "modules": sorted(list(f.producers_()) + list(f.filters_())),
    "es_producers": sorted(f.es_producers_()),
    "aliases": sorted(f.aliases_()),
    "task": sorted(x.label_() for x in f.HLTTask),
    "HLT_Two": f.HLT_Two.dumpPython(),
    "HLT_One": f.HLT_One.dumpPython(),
    "threshold": f.hltA.threshold.value(),
}, sys.stdout)
"""


class ConfigService(BaseHTTPRequestHandler):
    """The part of the HLT configuration service used by the script: one menu, latest version V3."""

    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        _, _, resource = url.path.partition("/sources")
        _, _, resource = resource.partition("/configs")
        status, reply = 404, {"detail": "not found"}
        if resource == "/latest-version" and query["series"] == ["/users/test/HLT"]:
            status, reply = 200, {"data": 3}
        elif resource == "/python" and query["cfg"] == ["/users/test/HLT/V3"]:
            status, reply = 200, {"data": {"cfg": MENU}}
        elif url.path.endswith("/sources"):
            status, reply = 200, {"data": {"names": ["gitlab", "offline-run3"]}}
        elif url.path.endswith("/configs"):
            status, reply = 200, {"data": {"/users/test/HLT": [{"name": "/users/test/HLT/V3", "version": 3}]}}
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(reply).encode())


class TestHLTPhase2ConfigFromDB(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), ConfigService)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.python_dir = os.path.join(self.tmp, "area", "src", "HLTrigger", "Configuration", "python")
        for name, text in OLD_FILES.items():
            self.write(os.path.join(self.python_dir, name), text)
        self.write(os.path.join(self.tmp, "stubs", "tsgauth.py"), TSGAUTH_STUB)

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def read(self, name):
        with open(os.path.join(self.python_dir, name)) as f:
            return f.read()

    def files(self, name):
        """Files below python/<name>, except the ones python makes when loading them."""
        top = os.path.join(self.python_dir, name)
        return {os.path.relpath(path, top) for path in glob.glob(os.path.join(top, "**"), recursive=True)
                if os.path.isfile(path) and not path.endswith(".pyc")}

    def run_script(self, *args, fails=False, **env):
        env = {**os.environ, "CMSSW_BASE": os.path.join(self.tmp, "area"), "no_proxy": "127.0.0.1",
               "NO_PROXY": "127.0.0.1", **env}
        env["PYTHONPATH"] = os.pathsep.join([os.path.join(self.tmp, "stubs")]
                                            + [p for p in [env.get("PYTHONPATH")] if p])
        host = f"http://127.0.0.1:{self.server.server_port}"
        res = subprocess.run([sys.executable, SCRIPT, "--host", host, *args], cwd=self.tmp, env=env,
                             capture_output=True, text=True)
        output = res.stdout + res.stderr
        if fails:
            self.assertNotEqual(res.returncode, 0, output)
            self.assertNotIn("Traceback", output)
        else:
            self.assertEqual(res.returncode, 0, output)
        return output

    def load(self, name):
        res = subprocess.run([sys.executable, "-c", LOADER, self.python_dir, name], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        return json.loads(res.stdout)

    def assertUntouched(self):
        for name, text in OLD_FILES.items():
            self.assertEqual(self.read(name), text, name)
        self.assertEqual(self.files("HLT_75e33"), {name[len("HLT_75e33/"):] for name in OLD_FILES if "/" in name})

    def test_gitlab_overwrites_HLT_75e33(self):
        output = self.run_script("gitlab:/users/test/HLT", "--verbose")

        # one file per object, nothing from the cmsDriver job, no __init__.py; files not in the menu are kept
        self.assertEqual(self.files("HLT_75e33"), EXPECTED_FILES | {"modules/hltNotInMenu_cfi.py", "test/README.md"})
        for name in ("HLT_75e33/modules/hltNotInMenu_cfi.py", "HLT_75e33/test/README.md"):
            self.assertEqual(self.read(name), OLD_FILES[name])
        self.assertIn("1 files already there are not in the menu", output)
        self.assertIn("modules/hltNotInMenu_cfi.py", output)

        cff = self.read("HLT_75e33_cff.py")
        self.assertIn("# menu: gitlab:/users/test/HLT/V3\n", cff)     # the latest version
        self.assertNotIn("process.", cff)
        # only the modules that no path, sequence or task imports are loaded explicitly
        self.assertEqual([line for line in cff.splitlines() if "/modules/" in line],
                         ['fragment.load("HLTrigger/Configuration/HLT_75e33/modules/hltAlias_cfi")'])

    def test_split_content(self):
        self.run_script("gitlab:/users/test/HLT/V3")
        menu = self.load("HLT_75e33")
        self.assertEqual(menu["schedule"], ["HLT_Two", "HLT_One", "HLTriggerFinalPath"])
        self.assertEqual(menu["modules"], ["hltA", "hltB", "hltBool", "hltC", "hltD", "hltInTask"])
        self.assertEqual(menu["es_producers"], ["hltESPA", "hltESPB"])
        self.assertEqual(menu["aliases"], ["hltAlias"])
        self.assertEqual(menu["task"], ["hltESPA", "hltInTask"])      # edmConfigSplit does not import hltESPA
        self.assertEqual(menu["HLT_Two"], "cms.Path(process.HLTOuterSequence+~process.hltC)\n")
        self.assertEqual(menu["HLT_One"], "cms.Path(process.HLTInnerSequence+cms.ignore(process.hltD))\n")
        self.assertEqual(menu["threshold"], 2.5)
        # same content as the single-file fragment
        self.run_script("gitlab:/users/test/HLT/V3", "--cff", "-o", "HLT_SINGLE_cff.py")
        self.assertEqual(self.load("HLT_SINGLE"), menu)

    def test_explicit_output(self):
        self.run_script("gitlab:/users/test/HLT/V3", "-o", "HLT_MYTEST_cff.py")
        self.assertEqual(self.files("HLT_MYTEST"), EXPECTED_FILES)
        self.assertEqual(self.load("HLT_MYTEST")["threshold"], 2.5)
        self.assertUntouched()

    def test_baseline(self):
        baseline = os.path.join(self.tmp, "baseline_cfg.py")
        self.write(baseline, 'import FWCore.ParameterSet.Config as cms\n'
                             'process = cms.Process("HLTX")\n'
                             'process.hltESPB = cms.ESProducer("ESProducerB", ComponentName = cms.string("hltESPB"))\n')
        self.run_script("gitlab:/users/test/HLT/V3", "-o", "HLT_MYTEST_cff.py", "--baseline", baseline)
        self.assertEqual(self.files("HLT_MYTEST"), EXPECTED_FILES - {"eventsetup/hltESPB_cfi.py"})

    def test_single_file(self):
        self.run_script("gitlab:/users/test/HLT/V3", "--cff", "-o", "HLT_SINGLE_cff.py")
        self.assertIn("fragment.hltA = cms.EDProducer(", self.read("HLT_SINGLE_cff.py"))
        # the configuration as it comes from the service: --no-split, and the default for other sources
        self.run_script("gitlab:/users/test/HLT/V3", "--no-split", "-o", "raw_gitlab.py")
        self.run_script("offline-run3:/users/test/HLT/V3", "-o", "raw_offline.py")
        self.assertEqual(self.read("raw_gitlab.py"), MENU)
        self.assertEqual(self.read("raw_offline.py"), MENU)
        for name in ("HLT_SINGLE", "raw_gitlab", "raw_offline"):
            self.assertFalse(os.path.exists(os.path.join(self.python_dir, name)))
        self.assertUntouched()

    def test_errors_write_nothing(self):
        self.assertIn("must be named HLT_<name>_cff.py",
                      self.run_script("gitlab:/users/test/HLT/V3", "-o", "menu.py", fails=True))
        self.assertIn("Available versions: /users/test/HLT/V3",
                      self.run_script("gitlab:/users/test/HLT/V9", fails=True))
        self.assertUntouched()
        # package not checked out
        empty = os.path.join(self.tmp, "empty")
        os.mkdir(empty)
        self.assertIn("git cms-addpkg", self.run_script("gitlab:/users/test/HLT/V3", fails=True, CMSSW_BASE=empty))
        self.assertEqual(os.listdir(empty), [])

    def test_inequivalent_split_is_rejected(self):
        # an edmConfigSplit that alters a parameter
        wrapper = os.path.join(self.tmp, "bin", "edmConfigSplit")
        self.write(wrapper, f'#!/bin/bash -e\n"{shutil.which("edmConfigSplit")}" "$@"\n'
                            'sed -i "s/2\\.5/3.5/" HLTrigger/Configuration/HLT_75e33/modules/hltA_cfi.py\n')
        os.chmod(wrapper, 0o755)
        output = self.run_script("gitlab:/users/test/HLT/V3", fails=True,
                                 PATH=os.path.dirname(wrapper) + os.pathsep + os.environ["PATH"])
        self.assertIn("1 objects differ from the single-file fragment, nothing written: producers_:hltA", output)
        self.assertUntouched()


if __name__ == "__main__":
    unittest.main()
