from __future__ import annotations

import logging
import sys
from pathlib import Path
from dotenv import load_dotenv

from moltbook.heartbeat import MoltHeartbeat
from moltbook.runner import MoltRunner
from runtime.bootstrap import create_runtime
from utils.logging import configure_logging


def main() -> None:
    project_root = Path(__file__).resolve().parent
    load_dotenv(project_root / ".env", override=False)
    configure_logging()

    logger = logging.getLogger("local_agent.molt")
    runtime = None
    exit_code = 0

    try:
        logger.info("Initializing Agent runtime.")

        runtime = create_runtime()

        runner = MoltRunner(
            agent_loop=runtime.agent_loop,
            memory=runtime.memory,
            policy=runtime.policy,
        )

        logger.info("Agent runtime initialized successfully.")

        heartbeat = MoltHeartbeat(
            callback=runner.run_cycle,
            policy=runtime.policy,
            memory=runtime.memory,
            lease_seconds=max(7200, runtime.agent_loop.config.max_runtime_seconds + 600),
        )

        health = runtime.health.check()
        logger.info(
            "runtime.health.checked | status=%s | components=%s",
            health["status"],
            {key: value["status"] for key, value in health["components"].items()},
        )

        heartbeat.run()

    except KeyboardInterrupt:
        logger.info("Agent interrupted by user.")

    except Exception:
        logger.exception("Agent runtime failed.")
        exit_code = 1

    finally:
        if runtime is not None:
            runtime.close()
            logger.info("Agent runtime shut down.")

    if exit_code:
        sys.exit(exit_code)


if __name__ == "__main__":
    main()
