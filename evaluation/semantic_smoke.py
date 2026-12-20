"""Opt-in model test. Sends synthetic fixtures only to the configured model endpoints."""
import json
import tempfile
from pathlib import Path

from verbhelm.factory import Factory


def check(value, outcome):
    if value.get("status") != outcome:
        raise RuntimeError((value.get("status"), value.get("reason"), outcome))
    return value


def exercise():
    with tempfile.TemporaryDirectory() as tmp:
        f = Factory(tmp)
        inputs = Path(tmp, "inputs")
        inputs.mkdir()
        table = inputs / "data.csv"
        table.write_text("id,cost,stock\nA,,3\nB,,2\nC,1,\nD,7,6\n", encoding="utf-8")
        check(f.call("factory_build", dict(agent="inventory", available=[], source="inputs/data.csv",
                                          goal="Report missing values by column")), "built")
        for i, (body, counts) in enumerate([
                (table.read_text(encoding="utf-8"), {"id": 0, "cost": 2, "stock": 1}),
                ("stock,cost,id\n,,1\n,2,2\n3,4,3\n", {"stock": 2, "cost": 1, "id": 0}),
                ("ürün,adet\nA,0\nB,10\n", {"ürün": 0, "adet": 0})]):
            table.write_text(body, encoding="utf-8")
            run = check(f.call("factory_execute", dict(agent="inventory", engine="model", judge=True)),
                        "completed")
            if json.loads(run["output"]) != {"missing": counts, "source": "inputs/data.csv"}:
                raise RuntimeError("Incorrect count mapping")
            print("CSV", i + 1, "matched", counts)

        examples = [
            ("english", "Summarize the supplied text in two bullet points.",
             ["The test ran on Monday.", "The team reduced latency by 40 percent.",
              "Errors dropped from 14 to 3.", "The next review will be on Friday.", "Lunch was served at noon."]),
            ("turkish", "Metni iki maddede özetle.",
             ["Deneme pazartesi başladı.", "Gecikme yüzde 40 azaldı.", "Hata sayısı 14'ten 3'e düştü.",
              "Cuma günü toplantı yapılacak.", "Öğlen yemek verildi."])]
        for name, goal, lines in examples:
            check(f.call("factory_build", dict(agent=name, available=[], goal=goal)), "built")
            run = check(f.call("factory_execute", dict(agent=name, engine="model", input=" ".join(lines),
                                                       max_tokens=24576)), "needs_review")
            expected = "\n".join("- " + s for s in lines[1:3])
            if run["output"] != expected:
                raise RuntimeError((name, "Review sentence choice", run["output"]))
            print(name, "matched both findings", run["trace"][-1]["attempts"][-1]["method"])


if __name__ == "__main__":
    exercise()
