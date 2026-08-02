"""Quick GEP verification"""
from gleanchwah.learning.gep.capsule_builder import Capsule
from gleanchwah.learning.gep.fitness_evaluator import FitnessEvaluator
from gleanchwah.learning.gep.gene_registry import Gene, GeneKind
from gleanchwah.learning.gep.mutation_engine import MutationEngine
from gleanchwah.learning.gep.selection_engine import ScoredVariant, SelectionEngine

gene1 = Gene(
    gene_id="calc-prompt-v1",
    kind=GeneKind.prompt_segment,
    content="Evaluate the given math expression safely.",
    source_skill="calculator",
)
gene2 = Gene(
    gene_id="calc-param-v1",
    kind=GeneKind.parameter,
    content='{"timeout": 5, "precision": 6}',
    source_skill="calculator",
)
capsule = Capsule(
    capsule_id="calc-gen0",
    skill_name="calculator",
    generation=0,
    genes=[gene1, gene2],
    name="calculator",
    description="Evaluate math expressions",
    instructions="Use _safe_eval.",
)

mutator = MutationEngine(seed=42)
evaluator = FitnessEvaluator()
selector = SelectionEngine(seed=42)

current = capsule
scores = []
for gen in range(1, 4):
    variant = mutator.parameter_jitter(current)
    fitness = evaluator.evaluate(
        variant,
        success_rate=0.90 + gen * 0.02,
        latency_ms=1500.0 - gen * 100,
    )
    scores.append(round(fitness.total, 4))
    scored = [ScoredVariant(variant=variant, fitness=fitness)]
    result = selector.elitism(scored, top_k=1)
    if result.selected:
        current = result.selected[0].variant.capsule
    print(f"Gen {gen}: fitness={fitness.total:.4f} strategy={variant.strategy.value}")

print(f"3-generation evolution: fitness={scores}")
print("GEP PASS" if len(scores) == 3 and all(s > 0 for s in scores) else "GEP FAIL")
