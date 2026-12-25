"""MedHELM plugin run-spec (requires local adapter-factory and deployment registration).

Run: medhelm-run --plugins medhelm_live_handoff.run_specs --run-entries
     'medication_handoff_live:n_cases=3,seed=20261225,model=...,model_deployment=...'
"""
from helm.benchmark.adaptation.adapter_spec import AdapterSpec
from helm.benchmark.run_spec import RunSpec,run_spec_function
from helm.benchmark.scenarios.scenario import ScenarioSpec
from helm.benchmark.metrics.metric import MetricSpec

@run_spec_function("medication_handoff_live")
def get_live_handoff_spec(n_cases: int = 40,seed: int = 20261225):
    return RunSpec(
        name="medication_handoff_live",
        scenario_spec=ScenarioSpec(
            class_name="medhelm_live_handoff.scenario.MedicationHandoffLiveScenario",
            args={"n_cases":int(n_cases),"seed":int(seed)},
        ),
        adapter_spec=AdapterSpec(method="medication_handoff",max_train_instances=0,
                                 num_train_trials=1,num_trials=1,num_outputs=1,
                                 temperature=0,max_tokens=1),
        metric_specs=[MetricSpec(class_name="medhelm_live_handoff.metric.MedicationHandoffLiveMetric")],
        groups=[],
    )
