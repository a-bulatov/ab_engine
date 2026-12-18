from ab_engine import register_rpc_list, call_rpc, Config
from ab_engine.env import DB_ENV
import asyncio

async def main():
    env = DB_ENV(c=3, d=4)
    x = await call_rpc("plugin", env, a=1, b=2)
    print(x)

if __name__ == '__main__':
    Config("plugin.yaml")
    register_rpc_list(Config().API) # регистрация API
    asyncio.run(main())