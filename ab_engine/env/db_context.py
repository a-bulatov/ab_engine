from typing import Callable, Optional
from ..db import DB, sql, JSON, CALLBACK, TUPLE
from .config import Config, LogLevel
from json5 import loads, dumps
from ..db.table import EnvTable
from inspect import iscoroutinefunction
from ..error import raise_error, Error
from collections import UserDict


class Property:

    def __init__(self, getter: Callable, setter: Callable ):
        self._getter = getter
        self._setter = setter

    @property
    def value(self):
        return self._getter()

    @value.setter
    def value(self, value):
        self._setter(value)


class DB_ENV(UserDict):

    def __init__(self, connection: str="", db_params:Optional[set]=None, notify=None, **kwargs):
        """
        Окружение для работы с БД
        :param connection: строка соеддинения или экземпляр DB_ENV, на основе которого нужно создать данный
        :param db_params: список имен переменных, которые должны передаваться в соединение с БД
        :param notify: список или функция, в которую будут переданы извещения о событиях
        :param kwargs: значения переменных
        """
        params = {}
        self._notify = notify
        if isinstance(connection, DB_ENV):
            env = connection
            db_params = env._db_params.copy() if db_params is None else db_params
            self._notify = env._notify if notify is None else notify
            params = env.data.copy()
            if "LIMIT" in params:
                del params["LIMIT"]
                db_params.discard("LIMIT")
            connection = env.connection_string
        elif isinstance(connection, DB):
            connection = DB.connection.connection_string

        self._db_params = set()
        if db_params:
            self._db_params.update(db_params)
        if "LIMIT" in kwargs:
            self._db_params.add("LIMIT")

        params.update(kwargs)
        super().__init__(params)

        if connection == "":
            self._connection_str =  ""
        else:
            self._parse_connection(connection, params)

        self._context = None
        self._on_commit = set()

        if "LIMIT" in kwargs:
            self._get_db()

    def _parse_connection(self, connection, params):
        if "://" not in connection:
            connection = Config().db_connection(connection)
        if "{" in connection and connection.endswith("}"):
            connection, x = connection.split("{", 1)
            p = loads(f"{{{x}")
            for x in p:
                if not x in self._db_params:
                    self._db_params.add(x)
            if params:
                p.update(params)
            params = p
        self.data.update(params)
        self._connection_str = connection

    @property
    def connection_string(self):
        # возвращает строку соединения
        if self._connection_str == "":
            self._parse_connection("", self.data)
        return self._connection_str

    def on_commit(self, callback:Callable, subscribe=True):
        """
        Позволяет добавить или удалить обработчик события подтверждения транзакции
        :param callback: функция, в которую первым атрибутом передается cсылка на окружение
                        если функция вернет False, то commit будет отменен и транзакция откатится (rollback)
        :param subscribe: True указывает, что данный обработчик подписывается на событие (по умолчанию)
        """
        if subscribe:
            self._on_commit.add(callback)
        elif callback in self._on_commit:
            self._on_commit.remove(callback)

    def __getitem__(self, key):
        if not self.has_item(key):
            raise_error("ENV_ATTR_NOT_EXISTS", name=key)
        ret = super().__getitem__(key)
        return ret.value if isinstance(ret, Property) else ret

    def __setitem__(self, key, value):
        if key == "LIMIT":
            self._db_params.add("LIMIT")
        x = self.data.get(key)
        if isinstance(x, Property):
            x.value = value
        else:
            super().__setitem__(key, value)

    def has_item(self, key):
        # возвращает True если в данном DB_ENV хранится переменная с именем key
        return key in self

    def _get_db(self):
        if len(self._db_params) > 0:
            s = self._connection_str + dumps({x:self[x] for x in self._db_params if self.has_item(x)})
        else:
            s = self._connection_str
        return DB(s, notify=self._notify)

    async def __aenter__(self):
        if self._context is not None:
            raise_error("ENV_CONTEXT_EXISTS")
        self._context = self._get_db()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if not self._context:
            return
        try:
            if not self._context.connection.in_transaction:
                return
            if exc_tb:
                await self.rollback()
            else:
                await  self.commit()
        finally:
            self._context = None

    async def sql(self, query, *args, **kwargs):
        # выполняет команду sql. если на момент вызова соединение с БД (транзакция) закрыто, то создает новое соединение

        def log_callback(q_text):
            cfg=Config()
            if cfg.log_level.value <= LogLevel.SQL.value and cfg.log_level != LogLevel.OFF:
                cfg.log(q_text, LogLevel.SQL)

        if self._context is None:
            await self.__aenter__()

        cmd, query = f"{query} ".split(" ", 1)
        cmd, query = cmd.strip().lower(), query.strip()
        if cmd=="*":
            query = "select * from\n" + query
        elif cmd==r"\call":
            query = await self._context.connection.parse_func(query, **kwargs)
        elif cmd==r"\d":
            return await self._context.connection.table_struct(query.strip())
        elif cmd==r"\json":
            query, params = query.split("(", 1)
            if params.lower() in ("json)", "jsonb)"):
                args = (kwargs,) + args
                kwargs = {}
                params = await self._context.connection.cast("$1", params[:-1].lower())
            args = args + (JSON,)
            key = "P_RA+MS_" + str(id(self))
            query = await self._context.connection.parse_func(query, key)
            query = query.replace(f"'{key}'", params)
        elif cmd:
            query = f"{cmd} {query}"

        need_db = True
        for x in args:
            if not DB.is_option(x):
                break
            elif isinstance(x, DB):
                need_db = False
                break
        if need_db:
            args += (self._context,)
        if Config.initialized:
            args += (CALLBACK(callback_function=log_callback, attribute_collection=self),)
        ret = await sql(query,*args, **kwargs)
        return ret

    @property
    def in_transaction(self):
        # возвращает True если в данном DB_ENV открыта транзакция
        return self._context.connection.in_transaction if self._context is not None else False

    async def commit(self):
        # подтверждает транзакцию и закрывает соединение с БД
        try:
            for x in list(self._on_commit):
                if iscoroutinefunction(x):
                    x = await x(self)
                else:
                    x = x(self)
                if x == False and self.in_transaction:
                    await self.rollback()
                    break
        except Exception as e:
            if self.in_transaction:
                self.rollback()
            raise e

        if self.in_transaction:
            await self._context.connection.commit()
        self._context = None

    async def rollback(self):
        # откатывает транзакцию и закрывает соединение с БД
        if self.in_transaction:
            await self._context.connection.rollback()
        self._context = None

    async def table(self, name, page_size=100, async_delay=0.000001, if_not_exists:Optional[list]=None):
        """
        :param name: имя таблицы
        :param page_size: количество строк таблицы, одновременно находящихся в памяти
        :param async_delay: задержка итерации цикла при использовании курсора как итератора
        :param if_not_exists: список команд, которые вызываются, если тавблица не существует
        :return: курсор для работы с таблицей
        """
        if self._context is None:
            await self.__aenter__()
        try:
            t = await EnvTable.create(name, self, page_size=page_size, async_delay=async_delay)
            return t
        except Error as e:
            if not e.code=="NA_TABLE" or not if_not_exists:
                raise e
        if isinstance(if_not_exists, str):
            if_not_exists = [if_not_exists]
        for x in if_not_exists:
            await self.sql(x)
        t = await EnvTable.create(name, self, page_size=page_size, async_delay=async_delay)
        return t

    @staticmethod
    async def garbage_collect():
        """
        сборка мусора и закрытие подвисших соединений
        """
        await DB.garbage_collect()
