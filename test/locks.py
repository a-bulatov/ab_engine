from ab_engine.env import DB_ENV
from asyncio import run

async def scenario():
    env = DB_ENV("postgresql://postgres:postgres@localhost/postgres", LIMIT=1)

    async with DB_ENV(env) as x:
        v = await x.sql("select version()")
        print(v)

run(scenario())