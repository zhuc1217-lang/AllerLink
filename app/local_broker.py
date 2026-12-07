"""Run the optional local aMQTT broker with loopback-only listening."""
import asyncio,os
from amqtt.broker import Broker

async def main():
    broker = Broker({"listeners":{"default":{"type":"tcp","bind":"127.0.0.1:"+os.getenv("ALLERLINK_BROKER_PORT","1883")}},
                     "plugins":{"amqtt.plugins.authentication.AnonymousAuthPlugin":{"allow_anonymous":True}}})
    await broker.start()
    try:
        await asyncio.Event().wait()
    finally:
        await broker.shutdown()

if __name__ == "__main__":
    asyncio.run(main())

