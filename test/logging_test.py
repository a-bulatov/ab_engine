from _imports import Config
from logging import INFO

cfg = Config({"logging":{
    "level": "info"
  }
})

print(cfg.log_level, cfg.log_level.name, cfg.log_level.value, INFO)
print(cfg.log_level <= "Debug") # False
print(cfg.log_level == "Info")  # True
print(cfg.log_level > "Info")   # False
print(cfg.log_level == INFO)    # True
print(cfg.log_level >= "Test")  # Ошибка т.к. нет уровня лога TEST