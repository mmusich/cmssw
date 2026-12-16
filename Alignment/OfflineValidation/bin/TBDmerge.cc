#include <cstdlib>
#include <filesystem>
#include <iostream>
#include <string>

#include "exceptions.h"
#include "toolbox.h"
#include "Options.h"

#include "boost/property_tree/ptree.hpp"
#include "boost/property_tree/json_parser.hpp"

#include "TString.h"

#include "Alignment/OfflineValidation/macros/loopAndPlot.C"
#include "Alignment/OfflineValidation/interface/TkAlStyle.h"

using namespace std;
using namespace AllInOneConfig;

namespace pt = boost::property_tree;

// Overlays the output of the TwoBodyDecayAnalyzer (TBD single jobs) for several alignments
int merge(int argc, char* argv[]) {
  // parse the command line
  Options options;
  options.helper(argc, argv);
  options.parser(argc, argv);

  // Read in AllInOne json config
  pt::ptree main_tree;
  pt::read_json(options.config, main_tree);

  const pt::ptree& alignments = main_tree.get_child("alignments");
  const pt::ptree& validation = main_tree.get_child("validation");

  // right label: from the validation, possibly overridden by the global merge style
  const pt::ptree style = main_tree.count("style") ? main_tree.get_child("style") : pt::ptree();
  std::string rlabel = validation.get<std::string>("customrighttitle", "");
  rlabel = style.get<std::string>("Rlabel", rlabel);
  const bool normalize = validation.get<bool>("normalize", true);

  TString filesAndLabels;
  for (const auto& childTree : alignments) {
    const std::string file = childTree.second.get<std::string>("file");
    const std::string title = childTree.second.get<std::string>("title", childTree.first);

    // remote access for files on EOS
    const std::string prefixToAdd = file.find("/eos/cms/") != std::string::npos ? "root://eoscms.cern.ch/" : "";
    filesAndLabels += prefixToAdd + file + "/TwoBodyDecayValidation.root=" + title + ",";
    std::cout << "TBDmerge: adding " << file << " with label '" << title << "'" << std::endl;
  }

  if (filesAndLabels.Length() == 0) {
    std::cerr << "TBDmerge: no input file to merge" << std::endl;
    return EXIT_FAILURE;
  }
  filesAndLabels.Remove(TString::kTrailing, ',');

  // the plots are saved in the current directory: move to the output one
  const std::string output = main_tree.get<std::string>("output", ".");
  std::filesystem::create_directories(output);
  std::filesystem::current_path(output);

  loopAndPlot(filesAndLabels, rlabel, normalize);

  return EXIT_SUCCESS;
}

#ifndef DOXYGEN_SHOULD_SKIP_THIS
int main(int argc, char* argv[]) { return exceptions<merge>(argc, argv); }
#endif
