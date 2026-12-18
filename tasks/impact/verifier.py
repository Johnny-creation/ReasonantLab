"""Check a physical hit, its energy accounting and the withdrawn control."""
from resonantlab.meter import measure


def verify(task, path, traces):
    rows = {key: measure(path / f"{key}.wav", "triangle") for key in task["conditions"]}
    strong, soft = traces["strike"], traces["soft"]
    ok = (strong["peak_force_N"] > soft["peak_force_N"] > 0
          and rows["strike"]["peak"] > rows["soft"]["peak"] > 0
          and rows["miss"]["peak"] == traces["miss"]["peak_force_N"] == 0
          and all(abs(record["energy_ratio"] - 1) < task["energy_tolerance"]
                  for record in (strong, soft)))
    return {"passed": ok, "measurements": rows}
