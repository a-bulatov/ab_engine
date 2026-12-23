from ab_engine.env import DB_ENV
from ab_engine.db.option import _LIMITS_, DB
from asyncio import run

async def scenario():
    env = DB_ENV("postgresql://localhost/limit_repeated", LIMIT=1)

    async with env:
        connection_hash = env._context._hash

    semaphore = _LIMITS_[connection_hash]

    await semaphore.acquire()
    assert semaphore.locked()

    async with env:
        pass

    if semaphore.locked():
        print(
        "Повторный вход DB_ENV с тем же LIMIT сбросил _value существующего "
        "семафора, хотя одно разрешение всё ещё удерживается"
        )
    else:
        print("OK !!!")

run(scenario())