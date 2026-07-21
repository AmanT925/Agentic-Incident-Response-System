"""CLI entrypoint for the incident response agent.

    python main.py demo            # run the full pipeline against a mock alert
    python main.py serve           # start the webhook server (uvicorn)
"""
import argparse
import json
import sys

from incident_agent.agent import run_incident_pipeline
from incident_agent.ingestion import mock_alert


def run_demo(service: str):
    alert = mock_alert(service=service)
    brief, pm = run_incident_pipeline(alert)

    print("\n================ INCIDENT BRIEF SUMMARY ================")
    print(brief.summary)
    print("==========================================================\n")

    out_path = f"postmortem_{alert.id}.md"
    with open(out_path, "w") as f:
        f.write(pm.markdown)
    print(f"Postmortem ({pm.generated_by}) written to {out_path}")


def run_serve():
    import uvicorn
    uvicorn.run("incident_agent.ingestion:app", host="0.0.0.0", port=8000, reload=False)


def main():
    parser = argparse.ArgumentParser(description="Agentic Incident Response System")
    sub = parser.add_subparsers(dest="command", required=True)

    demo_parser = sub.add_parser("demo", help="Run the full pipeline against a mock alert")
    demo_parser.add_argument("--service", default="checkout-service")

    sub.add_parser("serve", help="Start the alert ingestion webhook server")

    args = parser.parse_args()
    if args.command == "demo":
        run_demo(args.service)
    elif args.command == "serve":
        run_serve()


if __name__ == "__main__":
    main()
