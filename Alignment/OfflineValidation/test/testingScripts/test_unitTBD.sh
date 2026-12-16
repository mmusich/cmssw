#! /bin/bash

function die { echo $1: status $2 ; exit $2; }

echo "TESTING Alignment/TBD single configuration with json (full two-body decay constraint)..."
pushd test_yaml/TBD/single/testFull/unitTest/1/
./cmsRun validation_cfg.py config=validation.json || die "Failure running TBD single configuration with json (full constraint)" $?

echo "TESTING Alignment/TBD single configuration standalone..."
./cmsRun validation_cfg.py || die "Failure running TBD single configuration standalone" $?
popd

echo "TESTING Alignment/TBD single configuration with json (momentum constraint)..."
pushd test_yaml/TBD/single/testMomentum/unitTest/1/
./cmsRun validation_cfg.py config=validation.json || die "Failure running TBD single configuration with json (momentum constraint)" $?
popd

echo "TESTING TBD merge step"
pushd test_yaml/TBD/merge/testUnits/1/
./TBDmerge validation.json --verbose || die "Failure running TBD merge step" $?
popd
