from _imports import *
from json import dumps

@register_rpc("version")
def SQL():
    # чтобы функция зарегистрировалась как запрос, она не должна быть корутиной, не должна иметь параметров и должна называться SQL
    # если такая функция вернет строку, то эта строка будет использоваться как запрос
    # если функция вернет tuple, то первый элемент - запрос, а остальные - параметры args
    return("select version()", ONE)


@register_rpc
async def mul(a, b):
    return a * b


@register_rpc
async def ver2(env):
    # функция RPC может быть корутиной
    # если у функции задан параметр с именем env, то в него будет передан текущий контекст (наследник DB_ENV)
    x = await env.sql("select version()", ONE)
    return x.split("(",1)[0]

def hello(name="World"):
    return f"Hello {name}!"


async def main():
    register_rpc("hello", hello)
    register_rpc("plugin", "_plugin.py:test")

    x= await call_rpc("plugin", a=1, b=2, c=3)
    print(x)

    x = await call_rpc("mul", a=2, b=2)
    print(x)

    message = [
        {
            "method": "version",
            "id": 1
        },
        {
            "method": "ver2",
            "id": 2
        },
        {
            "method": "hello",
            "params": {"name": "all"},
            "id": 3
        },
        {
            "method": "plugin",
            "id": 4
        }
    ]
    lst = await call_json(message)
    for x in lst:
        print(x)

async def main2():
    register_rpc("test", "./_plugin.py")
    register_rpc("async", "./_plugin.py:async_test")
    x = await call_rpc("test", a=1, b=2)
    print("test", x)
    await call_rpc('async')

async def main3():
    register_rpc("plugin", "_plugin.py:with_env")
    env = DB_ENV(c=3, d=4)
    x = await call_rpc("plugin", env, a=1, b=2)
    print(x)


async def main4():
    register_rpc_list({
        "db_ver":{
           "sql": "select version()",
           "ext": "ONE",
           "group": "private",
            "help": "Версия PostgreSQL"
        },
        "hello": {
            "type":"self",
            "group": ["private","public"]
        },
        "hello2":{
            "sql":"""
            do $$
            declare
              nm varchar;
            begin
              nm = $name::varchar;
              raise notice 'Hello % !!', nm;
            end $$
            """,
            "ext": ["NOTICE","ONE"]
        },
        "set":{
            "sql":"set $key $value",
            "ext":"DB(valkey)"
        },
        "get":{
            "sql":"get $key",
            "ext":"DB(valkey)"
        }
    })

    x = await call_rpc("set", key="test", value=1234)
    print(x)
    x = await call_rpc("get", key="test")
    print(x)

    x = await call_rpc("hello2", name="Andrew")
    print(x)
    try:
        x = await call_rpc("db_ver")
        print(x)
    except Exception as e:
        print("не нашли db_ver")

    itf = RPCGroup(name="private")
    print(itf.db_ver.help)
    x = await itf.db_ver()
    print(x)

async def main5():
    register_rpc_list({'mul_sql': {'sql': 'select $a * $b', 'ext': 'ONE'}})
    x = await call_json({'method':'unknown_method','id':7})
    print(x)
    x = await call_json({'method':'mul_sql','params':{'a':3,'b':4},'id':1})
    print(x)

async def main6():
    x = await call_json({'method':'ver2'})
    print(dumps(x, indent=4))
    register_rpc_list({
        "null":{
            "type": "db",
            "function": "test_null"
        }})
    x = await call_json({'method':'null'})
    print(dumps(x, indent=4))

if __name__ == '__main__':
    Config("test.toml")
    run_async(main6())

