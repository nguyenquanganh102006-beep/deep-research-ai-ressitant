import unittest

from src.structured import graph, graph_extract as ge
from src.structured.graph_quality import reconcile

P = dict(paper_id="p", active_revision="r", authors=["Alex Doe"])


def process(text, items=(), section="EXPERIMENT"):
    c = dict(content=text, chunk_id="c", section_id="s", section_type=section)
    edges = [ge.edge(P,ge.entity(t,n,"p"),rel,text,"llm_extraction",c) for t,n,rel in items]
    result = reconcile(P,[c],edges)
    for e in result:
        assert graph.semantic_ok(e["predicate"],None,e["target"],e["props"],c), e
    return result


class GraphQuality(unittest.TestCase):
    def test_explicit_type_conflicts(self):
        def conflict(kind,label,relation,text):
            return graph._type_conflict(dict(dst=dict(type=kind,label=label),kind=relation,
                                             props=dict(evidence_text=text)))
        self.assertTrue(conflict("Method","Foo","PROPOSES","We introduce Foo, a benchmark for learning."))
        self.assertTrue(conflict("Dataset","Foo","EVALUATED_ON","We test on the Foo game."))
        self.assertFalse(conflict("Method","Foo","PROPOSES","We introduce Foo, a benchmark generation method."))
        self.assertFalse(conflict("Dataset","Foo","EVALUATED_ON","We test on the Foo game dataset."))

    def test_spelling_variants(self):
        self.assertEqual(ge.entity("Dataset","CIFAR10"),ge.entity("Dataset","CIFAR-10"))
        self.assertNotEqual(ge.entity("Dataset","CIFAR10"),ge.entity("Dataset","CIFAR100"))
        self.assertNotEqual(ge.entity("Dataset","ImageNet"),ge.entity("Dataset","ImageNet-1K"))
        self.assertEqual(ge.entity("Model","CNN"),ge.entity("Model","Convolutional neural network"))

    def test_evaluation_scope_and_lists(self):
        from src.structured.evaluation import explicit_evaluations
        quote="We evaluate our model, trained with synthetic scenes, on the KITTI dataset."
        self.assertEqual(list(explicit_evaluations("EXPERIMENT",quote)),[(quote,"KITTI",{})])
        for line in ("We will evaluate on MNIST.", "We do not test on MNIST.",
                     "We evaluate a model trained on CIFAR10.", "We evaluate a model fine-tuned on MNIST.",
                     "They evaluated on CIFAR10.", "We evaluate on CIFAR-10-Unknown.",
                     "We test on SQuAD 3.0.", "We evaluate on MNIST but train on CIFAR10."):
            with self.subTest(line=line):
                self.assertFalse(list(explicit_evaluations("EXPERIMENT",line)))
        self.assertFalse(list(explicit_evaluations("RELATED_WORK",quote)))
        for variant in ("CIFAR-10-C","SQuAD 2.0","SQuAD 1.1"):
            self.assertEqual([x[1] for x in explicit_evaluations("RESULT","We test on "+variant+".")],[variant])
        rows=list(explicit_evaluations("RESULT","We then evaluate our approach on MNIST, CIFAR10 and CIFAR100."))
        self.assertEqual([r[1] for r in rows],["MNIST","CIFAR10","CIFAR100"])

    def test_metric_and_alias(self):
        from src.structured.evaluation import explicit_evaluations
        text="BrightNet achieves 84.1% accuracy on CIFAR10."
        row,=process(text)
        self.assertEqual(row["target"]["label"],"CIFAR-10")
        self.assertEqual(row["props"]["result_value"],"84.1%")
        self.assertFalse(list(explicit_evaluations("RESULT",text.replace("CIFAR10","CIFAR10 and MNIST"))))
        self.assertFalse(list(explicit_evaluations("RESULT",text.replace("accuracy","improvement"))))

    def test_ranking_is_not_a_dataset_filter(self):
        from src.structured.graph_query import parse, ranking
        self.assertTrue(parse("Mô hình nào tốt nhất trên CIFAR-10?")["ranking"])
        self.assertFalse(ranking("Bài nào dùng phương pháp xếp hạng tài liệu?"))

    def test_coordinated(self):
        rows = process("We conduct experiments on the ALPHA-2 (including (NIR) images) and BETA datasets.")
        self.assertEqual([x["target"]["label"] for x in rows], ["ALPHA-2","BETA"])
        self.assertEqual(process("We test our model on a GPU."), [])

    def test_context(self):
        for line in ("We will evaluate on ABC dataset.", "We do not evaluate on ABC dataset.",
                     "We evaluate a model trained on ABC dataset.", "Others evaluate on ABC dataset.",
                     "We evaluate on ABC dataset but train on XYZ dataset."):
            self.assertEqual(process(line), [])
        self.assertFalse(process("We evaluate on ABC dataset.", section="RELATED_WORK"))

    def test_result(self):
        e, = process("Our BrightNet achieves 94.6% accuracy on the Delta dataset.")
        self.assertEqual(e["props"]["result_metric"], "accuracy")
        self.assertEqual(e["props"]["result_model"], "BrightNet")
        self.assertEqual(e["props"]["result_value"], "94.6%")
        self.assertFalse(process("Our BrightNet achieves 94.6% accuracy on Delta and Omega datasets."))
        e["props"]["result_value"] = "99%"
        self.assertFalse(graph.semantic_ok("EVALUATED_ON",None,e["target"],e["props"],
                          dict(section_type="EXPERIMENT",content=e["props"]["evidence_text"])))

    def test_alias(self):
        rows = process("Rapid Light Model (RLM) uses attention. RLM performs well.",
                       [("Model",x,"MENTIONS") for x in ("RLM","Rapid Light Model","Rapid Light Model (RLM)")])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["target"]["aliases"], ["RLM"])

    def test_noise(self):
        rows = process("Alex Doe used a batch size of 20 with TensorFlow.",
                       [("Method","Alex Doe","MENTIONS"), ("Method","batch size of 20","USES"),
                        ("Model","TensorFlow","USES")])
        self.assertEqual([(e["target"]["type"],e["predicate"]) for e in rows],[("Concept","MENTIONS")])

    def test_year_and_measurement(self):
        rows = process("The 2018 SAMPLE dataset contains 300 images.",
                       [("Dataset",n,"MENTIONS") for n in ("2018 SAMPLE dataset","300 images")])
        self.assertEqual([x["target"]["label"] for x in rows],["2018 SAMPLE"])

    def test_dataset_dedup(self):
        rows = process("We evaluate on the MNIST dataset.",
                       [("Dataset",x,"EVALUATED_ON") for x in ("MNIST","MNIST dataset")])
        self.assertEqual(len(rows),1)
