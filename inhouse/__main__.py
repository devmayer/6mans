import argparse
import asyncio
import logging
import os

import uvicorn

from . import config, replay
from .blackbox import BlackBox
from .engine import Engine
from .lab import Lab
from .web import create_app

log = logging.getLogger("inhouse")


class Server(uvicorn.Server):
    async def shutdown(self, sockets=None):
        self.config.app.state.hang_up()
        await super().shutdown(sockets)


async def every_second(*jobs):
    while True:
        for job in jobs:
            try:
                job()
            except Exception:
                log.exception("background job failed")
        await asyncio.sleep(1)


async def main(demo_mode):
    settings = config.load(demo_mode)
    box = BlackBox(settings.data_dir / ("demo-logs" if demo_mode else "logs"), version=os.environ.get("FLY_IMAGE_REF", ""))
    logging.getLogger().addHandler(box)
    box.start()
    try:
        await serve(demo_mode, settings, box)
    except Exception:
        log.exception("The bot can't go on")
        raise
    finally:
        box.stop()


async def serve(demo_mode, settings, box):
    bot = demo = desk = None
    if demo_mode:
        from .demo import Demo, DemoBridge, seed
        engine = seed(settings.data_dir / "demo.db")
        bridge = DemoBridge()
        demo = Demo(engine, bridge)
    else:
        from .bot import Bot
        engine = Engine(settings.data_dir / "inhouse.db")
        bot = Bot(engine, settings)
        bridge = bot.home
    lab = Lab(settings.data_dir / ("demo-lab" if demo_mode else "lab"))
    replay.keep = lab.hold
    servers = bot or demo
    if bot:
        from .copilot import CopilotLog
        from .support import Support
        lab.news = bot.copilot = CopilotLog(bridge)
        desk = Support(bridge)
    app = create_app(engine, bridge, settings, demo, servers, box, lab, desk)
    server = Server(uvicorn.Config(app, host=settings.host, port=settings.port, log_level="warning", log_config=None,
                                   timeout_graceful_shutdown=2, proxy_headers=True))
    tasks = [asyncio.create_task(server.serve()),
             asyncio.create_task(every_second(box.beat, bot.tick if bot else demo.tick)),
             asyncio.create_task(lab.work(lambda: {bridge.about()["id"]: engine}))]
    if bot:
        tasks += [asyncio.create_task(bot.start(settings.token)), asyncio.create_task(bot.copilot.run()), asyncio.create_task(desk.run())]
    log.info("Portal: %s", f"http://localhost:{settings.port}" if demo_mode else settings.public_url)
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            try:
                task.result()
            except Exception as exc:
                if type(exc).__name__ == "LoginFailure":
                    raise SystemExit("Discord refused the bot token. Check DISCORD_TOKEN in .env.") from None
                raise
    finally:
        if bot:
            try:
                await asyncio.wait_for(bot.copilot.flush(all=True), 5)  # uploads still waiting for their post
            except Exception as e:
                log.warning("The last copilot-log post failed: %s", type(e).__name__)
            await bot.close()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if demo:
            engine.db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="inhouse", description="Queue bot and web portal")
    parser.add_argument("--demo", action="store_true", help="run on this computer with made-up players, no Discord")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        asyncio.run(main(parser.parse_args().demo))
    except KeyboardInterrupt:
        pass
