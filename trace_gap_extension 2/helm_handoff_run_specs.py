"""CPU framework smoke test. simple/model1 is NOT a clinical language model."""
from helm.benchmark.run_spec import RunSpec,run_spec_function
from helm.benchmark.scenarios.scenario import ScenarioSpec
from helm.benchmark.metrics.metric import MetricSpec
from helm.benchmark.adaptation.common_adapter_specs import get_generation_adapter_spec
@run_spec_function('synthetic_medication_handoff_development')
def get_handoff_spec():
 return RunSpec(name='synthetic_medication_handoff_development',scenario_spec=ScenarioSpec(class_name='medhelm_plugin.MedicationHandoffScenario'),adapter_spec=get_generation_adapter_spec(instructions='',input_noun='',output_noun='',max_train_instances=0,max_tokens=1024,temperature=0),metric_specs=[MetricSpec(class_name='medhelm_plugin.MedicationHandoffMetric')],groups=[])
