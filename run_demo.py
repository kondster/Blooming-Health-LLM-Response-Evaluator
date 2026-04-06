"""End-to-end demo: exercises all endpoints with all sample cases."""

import asyncio
import json
import sys

from httpx import ASGITransport, AsyncClient

from main import app
from sample_data import SAMPLE_CASES


def pp(data):
    print(json.dumps(data, indent=2))


async def main():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:

        # ============================================================
        # 1. EVALUATE — good vs bad for each sample case
        # ============================================================
        print("=" * 70)
        print("1. SINGLE EVALUATION — All 3 sample cases (good + bad responses)")
        print("=" * 70)

        for case in SAMPLE_CASES:
            print(f"\n--- {case['id']}: {case['context']['directive'][:50]}... ---")

            for label in ("response_good", "response_bad"):
                payload = {
                    "context": {
                        "current_directive": case["context"]["directive"],
                        "conversation_history": case["context"]["conversation_history"],
                        "user_input": case["context"]["user_input"],
                    },
                    "response": case[label],
                }
                resp = await client.post("/api/evaluate", json=payload)
                data = resp.json()
                tag = "GOOD" if label == "response_good" else "BAD"
                print(f"\n  [{tag}] Overall: {data['overall_score']}")
                for dim, result in data["dimensions"].items():
                    print(f"    {dim:18s}: {result['score']:4.0f}/10  — {result['reasoning']}")
                if data["flags"]:
                    print(f"    Flags: {data['flags']}")
                if data["suggestions"]:
                    print(f"    Suggestions: {data['suggestions']}")

        # ============================================================
        # 2. BATCH EVALUATE — all good responses at once
        # ============================================================
        print("\n" + "=" * 70)
        print("2. BATCH EVALUATION — All 3 good responses")
        print("=" * 70)

        batch_payload = {
            "evaluations": [
                {
                    "context": {
                        "current_directive": case["context"]["directive"],
                        "conversation_history": case["context"]["conversation_history"],
                        "user_input": case["context"]["user_input"],
                    },
                    "response": case["response_good"],
                }
                for case in SAMPLE_CASES
            ]
        }
        resp = await client.post("/api/evaluate/batch", json=batch_payload)
        data = resp.json()
        agg = data["aggregate"]
        print(f"\n  Mean overall score: {agg['mean_overall_score']}")
        print(f"  Total evaluated:   {agg['total_evaluated']}")
        print(f"  Flagged count:     {agg['flagged_count']}")
        print(f"  Dimension averages:")
        for dim, avg in agg["dimension_averages"].items():
            print(f"    {dim:18s}: {avg}")

        # ============================================================
        # 3. COMPARE — A/B for each sample case
        # ============================================================
        print("\n" + "=" * 70)
        print("3. A/B COMPARISON — All 3 sample cases")
        print("=" * 70)

        for case in SAMPLE_CASES:
            print(f"\n--- {case['id']}: {case['context']['directive'][:50]}... ---")
            print(f"  Expected winner: {case['expected_winner']}")

            payload = {
                "context": {
                    "directive": case["context"]["directive"],
                    "conversation_history": case["context"]["conversation_history"],
                    "user_input": case["context"]["user_input"],
                },
                "response_a": case["response_good"],
                "response_b": case["response_bad"],
            }
            resp = await client.post("/api/compare", json=payload)
            data = resp.json()
            winner_label = "response_good" if data["winner"] == "a" else ("response_bad" if data["winner"] == "b" else "tie")
            match = "CORRECT" if winner_label == case["expected_winner"] else "MISMATCH"
            print(f"  Winner: {data['winner']} ({winner_label}) [{match}]")
            for dim, result in data["comparison"].items():
                print(f"    {dim:18s}: winner={result['winner']:3s}  — {result['reasoning']}")
            print(f"  Recommendation: {data['recommendation']}")

        # ============================================================
        # 4. IMPROVE — bad responses from each sample case
        # ============================================================
        print("\n" + "=" * 70)
        print("4. IMPROVE — All 3 bad responses")
        print("=" * 70)

        for case in SAMPLE_CASES:
            print(f"\n--- {case['id']}: {case['context']['directive'][:50]}... ---")

            payload = {
                "context": {
                    "current_directive": case["context"]["directive"],
                    "conversation_history": case["context"]["conversation_history"],
                    "user_input": case["context"]["user_input"],
                },
                "response": case["response_bad"],
            }
            resp = await client.post("/api/improve", json=payload)
            data = resp.json()
            print(f"  Original score:  {data['original_score']}")
            print(f"  Improved score:  {data['improved_score']}")
            delta = data["improved_score"] - data["original_score"]
            print(f"  Delta:           {'+' if delta >= 0 else ''}{delta}")
            print(f"  Original:  \"{case['response_bad'][:80]}...\"")
            print(f"  Improved:  \"{data['improved_response']}\"")
            print(f"  Changes made:")
            for change in data["changes_made"]:
                print(f"    - {change}")

        # ============================================================
        # 5. HEALTH CHECK
        # ============================================================
        print("\n" + "=" * 70)
        print("5. HEALTH CHECK")
        print("=" * 70)
        resp = await client.get("/health")
        print(f"  {resp.json()}")

        print("\n" + "=" * 70)
        print("DONE — All endpoints exercised successfully.")
        print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
