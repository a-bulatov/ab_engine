from ab_engine.env import DB_ENV
from ab_engine.db.option import _LIMITS_, DB
from asyncio import run
import gc

async def scenario():
    dsn = "postgresql://localhost/limit_connect_error"
    env = DB_ENV(dsn, LIMIT=1)

    try:
        async with env:
            await env.sql("select 1")
    except Exception as e:
        ...

    del env
    gc.collect()
    await DB.garbage_collect()

    semaphore = _LIMITS_[hash(dsn)]
    if semaphore.locked():
        print(
            "LIMIT был захвачен в _before_open(), но не освобождён "
            "после ошибки AsyncConnection.connect() и сборки мусора"
        )
    else:
        print("OK !!!")

run(scenario())