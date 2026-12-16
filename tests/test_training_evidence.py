import tempfile
import unittest
from pathlib import Path

import pymupdf

from src.training_evidence import find_training_evidence


class TrainingEvidenceTests(unittest.TestCase):
    algorithm = (
        "Algorithm 2 AUR, Actor-Critic Style\n"
        "Run policy for sixteen timesteps.\n"
        "Compute advantage estimates.\n"
        "Optimize the surrogate with minibatches."
    )
    asks_normalization = "Does AUR normalize advantages over each minibatch or the rollout?"
    asks_cutoff = "Does AUR use bootstrap values when a rollout is cut off by a time limit?"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "training.pdf"

    def write_pdf(self, *pages):
        with pymupdf.open() as document:
            for source in pages:
                document.new_page().insert_text((50, 70), source, fontsize=10)
            document.save(self.path)

    def test_minibatch_in_optimization_does_not_provide_normalization_scope(self):
        self.write_pdf(self.algorithm, "We use a truncated variant of generalized advantage estimation.")

        for question, kind in [(self.asks_normalization, "normalization"), (self.asks_cutoff, "trajectory_end")]:
            evidence = find_training_evidence(self.path, question, [{"page_start": 1}])
            self.assertEqual(evidence["training_question"], kind)
            self.assertIn("\nCompute advantage estimates.", evidence["content"])
            self.assertIn("\nOptimize the surrogate", evidence["content"])
            self.assertEqual(evidence["related"], [])

    def test_preserves_explicit_settings_outside_the_retrieved_page(self):
        self.write_pdf(
            self.algorithm,
            "Normalize advantages using the mean and variance of each minibatch.",
            "For a time limit, bootstrap from the value of the final observation.",
        )

        normalization = find_training_evidence(self.path, self.asks_normalization, [{"page_start": 1}])
        end = find_training_evidence(self.path, self.asks_cutoff, [{"page_start": 1}])

        self.assertEqual([item["page_start"] for item in normalization["related"]], [2])
        self.assertEqual([item["page_start"] for item in end["related"]], [3])
        self.assertIsNone(find_training_evidence(
            self.path, self.asks_normalization.replace("AUR", "PTO"), [{"page_start": 1}],
        ))

    def test_keeps_required_and_optional_loss_components_together(self):
        self.write_pdf(
            "When the policy shares parameters with the value function, the loss combines\n"
            "the policy surrogate and a critic error term. We may add an entropy bonus\n"
            "to promote exploration. Our evaluation follows below."
        )

        evidence = find_training_evidence(
            self.path, "Which loss terms are used when the policy and value function share parameters?",
            [{"page_start": 1}],
        )

        self.assertIn("policy surrogate and a critic error term", evidence["content"])
        self.assertIn("may add an entropy bonus", evidence["content"])
        self.assertNotIn("Our evaluation", evidence["content"])

    def test_reference_ratio_links_definition_to_the_labeled_starting_point(self):
        self.write_pdf(
            "The probability ratio r(thetaold) = 1 at the reference policy.\n\n"
            "Figure 2: The probability ratio plot marks the starting point, i.e., r = 1."
        )
        question = "What does the ratio at theta_old mean?"

        result = find_training_evidence(self.path, question, [{"page_start": 1}])

        self.assertEqual(result["training_question"], "reference_ratio")
        self.assertIn("r(thetaold) = 1", result["content"])
        self.assertIn("starting point", result["related"][0]["content"])
        self.assertIsNone(find_training_evidence(
            self.path, "What is the definition of the probability ratio?", [{"page_start": 1}],
        ))
