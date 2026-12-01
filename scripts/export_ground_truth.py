"""Write the true causal graph (used ONLY for scoring, never given to discovery) and a sample simulated dataset."""
import sys; sys.path.insert(0, "src")
from cgt.sim.gearbox import GearboxSim, scenario, save_ground_truth, observed_columns
save_ground_truth("results/ground_truth.json")
df = GearboxSim(scenario("S2_hidden_cooler", seed=0)).run()
df[observed_columns(df)].to_csv("results/sample_S2_observed.csv", index=False)
print("wrote results/ground_truth.json and results/sample_S2_observed.csv", df.shape)
