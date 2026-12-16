// -*- C++ -*-
//
// Package:    Alignment/OfflineValidation
// Class:      TwoBodyDecayAnalyzer
//
/**\class TwoBodyDecayAnalyzer TwoBodyDecayAnalyzer.cc Alignment/OfflineValidation/plugins/TwoBodyDecayAnalyzer.cc

 Description: monitors the kinematics of a two-body decay (e.g. Z->mumu) along the
              steps of the alignment track refitting sequence.

 Implementation:
     For each of the configured track collections (by default: the ALCARECO input,
     the first refit, the hit-filtered refit and the final, possibly two-body-decay
     constrained, refit), the analyzer selects the opposite-charge pair of tracks
     with the largest scalar pT sum and fills, in a dedicated directory per collection:
       - the mother candidate kinematics (mass, pT, pz, eta, phi);
       - the daughter kinematics and impact parameters w.r.t. the beam spot;
       - the result of a Kalman vertex fit of the pair, and the mother/daughter
         kinematics recomputed at the fitted vertex.
     Histogram names carry the collection label as prefix, so that the output can
     be compared across alignments with the TkAl all-in-one tool (TBDmerge).
*/
//
// Original Author:  Marco Musich
//         Created:  Thu, 27 Jun 2024 10:15:04 GMT
//
//

// system include files
#include <array>
#include <cmath>
#include <string>
#include <vector>

// user include files
#include "CommonTools/UtilAlgos/interface/TFileService.h"
#include "DataFormats/BeamSpot/interface/BeamSpot.h"
#include "DataFormats/Math/interface/LorentzVector.h"
#include "DataFormats/TrackReco/interface/Track.h"
#include "DataFormats/TrackReco/interface/TrackFwd.h"
#include "FWCore/Framework/interface/Event.h"
#include "FWCore/Framework/interface/Frameworkfwd.h"
#include "FWCore/Framework/interface/MakerMacros.h"
#include "FWCore/Framework/interface/one/EDAnalyzer.h"
#include "FWCore/MessageLogger/interface/MessageLogger.h"
#include "FWCore/ParameterSet/interface/ConfigurationDescriptions.h"
#include "FWCore/ParameterSet/interface/ParameterSet.h"
#include "FWCore/ParameterSet/interface/ParameterSetDescription.h"
#include "FWCore/ServiceRegistry/interface/Service.h"
#include "FWCore/Utilities/interface/InputTag.h"
#include "RecoVertex/KalmanVertexFit/interface/KalmanVertexFitter.h"
#include "RecoVertex/VertexPrimitives/interface/TransientVertex.h"
#include "TrackingTools/Records/interface/TransientTrackRecord.h"
#include "TrackingTools/TransientTrack/interface/TransientTrack.h"
#include "TrackingTools/TransientTrack/interface/TransientTrackBuilder.h"

// ROOT includes
#include "TH1F.h"
#include "TMath.h"
#include "TProfile.h"

namespace {
  constexpr double cmToUm = 1.e4;

  // indices of the daughters in the per-collection histogram arrays
  enum Daughter { kMinus = 0, kPlus = 1, kNDaughters = 2 };
  const std::array<std::string, kNDaughters> daughterNames{{"MuMinus", "MuPlus"}};
  const std::array<std::string, kNDaughters> daughterTitles{{"#mu^{-}", "#mu^{+}"}};

  struct DaughterHistos {
    TH1F* pt;
    TH1F* pz;
    TH1F* eta;
    TH1F* phi;
    TH1F* dxy;
    TH1F* dz;
    TH1F* dxyErr;
    TH1F* dzErr;
    TH1F* ptAfterVtxFit;
    TH1F* pzAfterVtxFit;
    TH1F* phiAfterVtxFit;
  };

  struct CollectionHistos {
    // bookkeeping
    TH1F* nTracks;
    TH1F* validPair;
    TH1F* vtxFitOk;

    // mother candidate from the track momenta at the point of closest approach
    TH1F* mass;
    TH1F* pt;
    TH1F* pz;
    TH1F* eta;
    TH1F* phi;

    // di-track vertex
    TH1F* vtxX;
    TH1F* vtxY;
    TH1F* vtxZ;
    TH1F* vtxNormChi2;
    TH1F* vtxProb;

    // mother candidate from the track momenta at the fitted vertex
    TH1F* massAfterVtxFit;
    TH1F* ptAfterVtxFit;
    TH1F* pzAfterVtxFit;
    TH1F* phiAfterVtxFit;

    // impact parameter uncertainties (both daughters)
    TProfile* dxyErrVsPt;
    TProfile* dzErrVsPt;
    TProfile* dxyErrVsPhi;
    TProfile* dzErrVsPhi;
    TProfile* dxyErrVsEta;
    TProfile* dzErrVsEta;

    std::array<DaughterHistos, kNDaughters> daughters;
  };

  struct TrackCollectionMonitor {
    std::string label;
    edm::EDGetTokenT<reco::TrackCollection> token;
    CollectionHistos histos;
  };
}  // namespace

class TwoBodyDecayAnalyzer : public edm::one::EDAnalyzer<edm::one::SharedResources> {
public:
  explicit TwoBodyDecayAnalyzer(const edm::ParameterSet&);
  ~TwoBodyDecayAnalyzer() override = default;

  static void fillDescriptions(edm::ConfigurationDescriptions& descriptions);

private:
  void beginJob() override;
  void analyze(const edm::Event&, const edm::EventSetup&) override;

  void bookHistograms(TFileDirectory& dir, const std::string& label, CollectionHistos& h) const;
  void analyzeTrackCollection(const reco::TrackCollection& tracks,
                              const reco::BeamSpot& beamSpot,
                              const TransientTrackBuilder& theTTBuilder,
                              CollectionHistos& h) const;

  // es consumes
  const edm::ESGetToken<TransientTrackBuilder, TransientTrackRecord> ttkbuilderToken_;

  // event consumes
  const edm::EDGetTokenT<reco::BeamSpot> beamSpotToken_;
  std::vector<TrackCollectionMonitor> monitors_;

  // configuration
  const double daughterMass_;
  const int massBins_;
  const double massMin_;
  const double massMax_;
  const double ptMax_;
  const double pzMax_;
};

//
// constructors and destructor
//
TwoBodyDecayAnalyzer::TwoBodyDecayAnalyzer(const edm::ParameterSet& iConfig)
    : ttkbuilderToken_(esConsumes(edm::ESInputTag("", "TransientTrackBuilder"))),
      beamSpotToken_(consumes<reco::BeamSpot>(iConfig.getParameter<edm::InputTag>("beamSpot"))),
      daughterMass_(iConfig.getParameter<double>("daughterMass")),
      massBins_(iConfig.getParameter<int>("massBins")),
      massMin_(iConfig.getParameter<double>("massMin")),
      massMax_(iConfig.getParameter<double>("massMax")),
      ptMax_(iConfig.getParameter<double>("ptMax")),
      pzMax_(iConfig.getParameter<double>("pzMax")) {
  usesResource(TFileService::kSharedResource);

  const auto& collections = iConfig.getParameter<std::vector<edm::ParameterSet>>("trackCollections");
  monitors_.reserve(collections.size());
  for (const auto& pset : collections) {
    monitors_.push_back({pset.getParameter<std::string>("label"),
                         consumes<reco::TrackCollection>(pset.getParameter<edm::InputTag>("src")),
                         {}});
  }
}

//
// member functions
//

// ------------ method called for each event  ------------
void TwoBodyDecayAnalyzer::analyze(const edm::Event& iEvent, const edm::EventSetup& iSetup) {
  const auto& theTTBuilder = iSetup.getData(ttkbuilderToken_);
  const auto& beamSpot = iEvent.get(beamSpotToken_);

  for (auto& monitor : monitors_) {
    // collections downstream of a filter (e.g. the AlignmentTrackSelector) may be missing
    const auto hTracks = iEvent.getHandle(monitor.token);
    if (!hTracks.isValid()) {
      LogDebug("TwoBodyDecayAnalyzer") << "Track collection " << monitor.label << " is not available";
      continue;
    }
    analyzeTrackCollection(*hTracks, beamSpot, theTTBuilder, monitor.histos);
  }
}

void TwoBodyDecayAnalyzer::analyzeTrackCollection(const reco::TrackCollection& tracks,
                                                  const reco::BeamSpot& beamSpot,
                                                  const TransientTrackBuilder& theTTBuilder,
                                                  CollectionHistos& h) const {
  h.nTracks->Fill(tracks.size());

  // select the opposite-charge pair with the largest scalar pT sum
  int iBest = -1, jBest = -1;
  double bestSumPt = -1.;
  for (unsigned int i = 0; i < tracks.size(); ++i) {
    for (unsigned int j = i + 1; j < tracks.size(); ++j) {
      if (tracks[i].charge() * tracks[j].charge() >= 0)
        continue;
      const double sumPt = tracks[i].pt() + tracks[j].pt();
      if (sumPt > bestSumPt) {
        bestSumPt = sumPt;
        iBest = i;
        jBest = j;
      }
    }
  }

  const bool isValidPair = (iBest >= 0);
  h.validPair->Fill(isValidPair ? 1 : 0);
  if (!isValidPair) {
    LogDebug("TwoBodyDecayAnalyzer") << "No opposite-charge track pair found among " << tracks.size() << " tracks";
    return;
  }

  // order the pair as (negative, positive)
  const bool firstIsNegative = tracks[iBest].charge() < 0;
  const std::array<const reco::Track*, kNDaughters> daughters{
      {&tracks[firstIsNegative ? iBest : jBest], &tracks[firstIsNegative ? jBest : iBest]}};

  // daughters at the point of closest approach to the beam line
  math::XYZTLorentzVector mother;
  for (unsigned int d = 0; d < kNDaughters; ++d) {
    const reco::Track& track = *daughters[d];
    auto& dh = h.daughters[d];
    mother +=
        math::XYZTLorentzVector(math::PtEtaPhiMLorentzVector(track.pt(), track.eta(), track.phi(), daughterMass_));

    const double dxyErr = track.dxyError() * cmToUm;
    const double dzErr = track.dzError() * cmToUm;
    dh.pt->Fill(track.pt());
    dh.pz->Fill(track.pz());
    dh.eta->Fill(track.eta());
    dh.phi->Fill(track.phi());
    dh.dxy->Fill(track.dxy(beamSpot.position()) * cmToUm);
    dh.dz->Fill(track.dz(beamSpot.position()));
    dh.dxyErr->Fill(dxyErr);
    dh.dzErr->Fill(dzErr);

    h.dxyErrVsPt->Fill(track.pt(), dxyErr);
    h.dzErrVsPt->Fill(track.pt(), dzErr);
    h.dxyErrVsPhi->Fill(track.phi(), dxyErr);
    h.dzErrVsPhi->Fill(track.phi(), dzErr);
    h.dxyErrVsEta->Fill(track.eta(), dxyErr);
    h.dzErrVsEta->Fill(track.eta(), dzErr);
  }

  h.mass->Fill(mother.M());
  h.pt->Fill(mother.Pt());
  h.pz->Fill(mother.Pz());
  h.eta->Fill(mother.Eta());
  h.phi->Fill(mother.Phi());

  // Kalman vertex fit of the selected pair, without constraint
  const std::vector<reco::TransientTrack> tTracks{theTTBuilder.build(*daughters[kMinus]),
                                                  theTTBuilder.build(*daughters[kPlus])};
  const TransientVertex vertex = KalmanVertexFitter().vertex(tTracks);
  const bool fitOk = vertex.isValid() && vertex.degreesOfFreedom() > 0;
  h.vtxFitOk->Fill(fitOk ? 1 : 0);
  if (!fitOk) {
    LogDebug("TwoBodyDecayAnalyzer") << "Di-track vertex fit failed";
    return;
  }

  const GlobalPoint& vtxPos = vertex.position();
  h.vtxX->Fill(vtxPos.x());
  h.vtxY->Fill(vtxPos.y());
  h.vtxZ->Fill(vtxPos.z());
  h.vtxNormChi2->Fill(vertex.normalisedChiSquared());
  h.vtxProb->Fill(TMath::Prob(vertex.totalChiSquared(), std::lround(vertex.degreesOfFreedom())));

  // recompute the momenta at the fitted vertex
  std::array<math::XYZTLorentzVector, kNDaughters> p4AfterVtxFit;
  for (unsigned int d = 0; d < kNDaughters; ++d) {
    const auto tscp = tTracks[d].trajectoryStateClosestToPoint(vtxPos);
    if (!tscp.isValid()) {
      LogDebug("TwoBodyDecayAnalyzer") << "Invalid trajectory state at the fitted vertex for " << daughterNames[d];
      return;
    }
    const GlobalVector& mom = tscp.momentum();
    p4AfterVtxFit[d].SetPxPyPzE(mom.x(), mom.y(), mom.z(), std::sqrt(mom.mag2() + daughterMass_ * daughterMass_));
  }

  for (unsigned int d = 0; d < kNDaughters; ++d) {
    auto& dh = h.daughters[d];
    dh.ptAfterVtxFit->Fill(p4AfterVtxFit[d].Pt());
    dh.pzAfterVtxFit->Fill(p4AfterVtxFit[d].Pz());
    dh.phiAfterVtxFit->Fill(p4AfterVtxFit[d].Phi());
  }

  const math::XYZTLorentzVector motherAfterVtxFit = p4AfterVtxFit[kMinus] + p4AfterVtxFit[kPlus];
  h.massAfterVtxFit->Fill(motherAfterVtxFit.M());
  h.ptAfterVtxFit->Fill(motherAfterVtxFit.Pt());
  h.pzAfterVtxFit->Fill(motherAfterVtxFit.Pz());
  h.phiAfterVtxFit->Fill(motherAfterVtxFit.Phi());
}

void TwoBodyDecayAnalyzer::bookHistograms(TFileDirectory& dir, const std::string& label, CollectionHistos& h) const {
  // histogram names are prefixed with the collection label to be unique within the file
  auto book = [&](const std::string& name, const std::string& title, int nbins, double xmin, double xmax) {
    return dir.make<TH1F>((label + "_" + name).c_str(), (label + ";" + title).c_str(), nbins, xmin, xmax);
  };
  auto bookProfile = [&](const std::string& name, const std::string& title, int nbins, double xmin, double xmax) {
    return dir.make<TProfile>((label + "_" + name).c_str(), (label + ";" + title).c_str(), nbins, xmin, xmax);
  };

  h.nTracks = book("nTracks", "number of tracks;events", 20, -0.5, 19.5);
  h.validPair = book("validPair", "opposite-charge pair found;events", 2, -0.5, 1.5);
  h.vtxFitOk = book("vtxFitOk", "di-track vertex fit successful;events", 2, -0.5, 1.5);

  h.mass = book("Mass", "di-track invariant mass [GeV];events", massBins_, massMin_, massMax_);
  h.pt = book("Pt", "di-track p_{T} [GeV];events", 100, 0., ptMax_);
  h.pz = book("Pz", "di-track p_{z} [GeV];events", 100, -pzMax_, pzMax_);
  h.eta = book("Eta", "di-track #eta;events", 100, -8., 8.);
  h.phi = book("Phi", "di-track #phi;events", 64, -M_PI, M_PI);

  h.vtxX = book("Vertex_x", "di-track vertex x [cm];events", 100, -0.5, 0.5);
  h.vtxY = book("Vertex_y", "di-track vertex y [cm];events", 100, -0.5, 0.5);
  h.vtxZ = book("Vertex_z", "di-track vertex z [cm];events", 100, -20., 20.);
  h.vtxNormChi2 = book("Vertex_NormChi2", "di-track vertex #chi^{2}/ndf;events", 100, 0., 10.);
  h.vtxProb = book("Vertex_Prob", "di-track vertex probability;events", 100, 0., 1.);

  h.massAfterVtxFit =
      book("Mass_AfterVtxFit", "di-track invariant mass after vertex fit [GeV];events", massBins_, massMin_, massMax_);
  h.ptAfterVtxFit = book("Pt_AfterVtxFit", "di-track p_{T} after vertex fit [GeV];events", 100, 0., ptMax_);
  h.pzAfterVtxFit = book("Pz_AfterVtxFit", "di-track p_{z} after vertex fit [GeV];events", 100, -pzMax_, pzMax_);
  h.phiAfterVtxFit = book("Phi_AfterVtxFit", "di-track #phi after vertex fit;events", 64, -M_PI, M_PI);

  h.dxyErrVsPt = bookProfile("dxyErrVsPt", "track p_{T} [GeV];#LT#sigma_{d_{xy}}#GT [#mum]", 50, 0., ptMax_);
  h.dzErrVsPt = bookProfile("dzErrVsPt", "track p_{T} [GeV];#LT#sigma_{d_{z}}#GT [#mum]", 50, 0., ptMax_);
  h.dxyErrVsPhi = bookProfile("dxyErrVsPhi", "track #phi;#LT#sigma_{d_{xy}}#GT [#mum]", 48, -M_PI, M_PI);
  h.dzErrVsPhi = bookProfile("dzErrVsPhi", "track #phi;#LT#sigma_{d_{z}}#GT [#mum]", 48, -M_PI, M_PI);
  h.dxyErrVsEta = bookProfile("dxyErrVsEta", "track #eta;#LT#sigma_{d_{xy}}#GT [#mum]", 48, -4., 4.);
  h.dzErrVsEta = bookProfile("dzErrVsEta", "track #eta;#LT#sigma_{d_{z}}#GT [#mum]", 48, -4., 4.);

  for (unsigned int d = 0; d < kNDaughters; ++d) {
    const std::string& n = daughterNames[d];
    const std::string& t = daughterTitles[d];
    auto& dh = h.daughters[d];
    dh.pt = book(n + "_Pt", t + " p_{T} [GeV];tracks", 100, 0., ptMax_);
    dh.pz = book(n + "_Pz", t + " p_{z} [GeV];tracks", 100, -pzMax_, pzMax_);
    dh.eta = book(n + "_Eta", t + " #eta;tracks", 48, -4., 4.);
    dh.phi = book(n + "_Phi", t + " #phi;tracks", 64, -M_PI, M_PI);
    dh.dxy = book(n + "_dxy", t + " d_{xy}(beam spot) [#mum];tracks", 100, -500., 500.);
    dh.dz = book(n + "_dz", t + " d_{z}(beam spot) [cm];tracks", 100, -20., 20.);
    dh.dxyErr = book(n + "_dxyErr", t + " #sigma_{d_{xy}} [#mum];tracks", 100, 0., 100.);
    dh.dzErr = book(n + "_dzErr", t + " #sigma_{d_{z}} [#mum];tracks", 100, 0., 200.);
    dh.ptAfterVtxFit = book(n + "_Pt_AfterVtxFit", t + " p_{T} after vertex fit [GeV];tracks", 100, 0., ptMax_);
    dh.pzAfterVtxFit = book(n + "_Pz_AfterVtxFit", t + " p_{z} after vertex fit [GeV];tracks", 100, -pzMax_, pzMax_);
    dh.phiAfterVtxFit = book(n + "_Phi_AfterVtxFit", t + " #phi after vertex fit;tracks", 64, -M_PI, M_PI);
  }
}

void TwoBodyDecayAnalyzer::beginJob() {
  edm::Service<TFileService> fs;
  for (auto& monitor : monitors_) {
    TFileDirectory dir = fs->mkdir(monitor.label);
    bookHistograms(dir, monitor.label, monitor.histos);
  }
}

// ------------ method fills 'descriptions' with the allowed parameters for the module  ------------
void TwoBodyDecayAnalyzer::fillDescriptions(edm::ConfigurationDescriptions& descriptions) {
  edm::ParameterSetDescription desc;
  desc.setComment(
      "Monitors the kinematics of a two-body decay (e.g. Z->mumu) along the steps of the track refitting sequence");

  edm::ParameterSetDescription collection;
  collection.add<std::string>("label", "")->setComment("name of the output directory and histogram prefix");
  collection.add<edm::InputTag>("src", edm::InputTag(""))->setComment("input track collection");

  auto makeCollection = [](const std::string& label, const std::string& src) {
    edm::ParameterSet pset;
    pset.addParameter<std::string>("label", label);
    pset.addParameter<edm::InputTag>("src", edm::InputTag(src));
    return pset;
  };
  const std::vector<edm::ParameterSet> defaultCollections{makeCollection("alcareco", "ALCARECOTkAlZMuMu"),
                                                          makeCollection("refit1", "FirstTrackRefitter"),
                                                          makeCollection("refit2", "HitFilteredTracksTrackFitter"),
                                                          makeCollection("final", "FinalTrackRefitter")};
  desc.addVPSet("trackCollections", collection, defaultCollections)
      ->setComment("track collections to monitor, in the order of the refitting sequence");

  desc.add<edm::InputTag>("beamSpot", edm::InputTag("offlineBeamSpot"));
  desc.add<double>("daughterMass", 0.105658)->setComment("mass hypothesis of the daughters [GeV]");
  desc.add<int>("massBins", 100);
  desc.add<double>("massMin", 70.)->setComment("lower edge of the invariant mass histograms [GeV]");
  desc.add<double>("massMax", 110.)->setComment("upper edge of the invariant mass histograms [GeV]");
  desc.add<double>("ptMax", 200.)->setComment("upper edge of the pT histograms [GeV]");
  desc.add<double>("pzMax", 300.)->setComment("range of the pz histograms [GeV]");
  descriptions.addWithDefaultLabel(desc);
}

//define this as a plug-in
DEFINE_FWK_MODULE(TwoBodyDecayAnalyzer);
