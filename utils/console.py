from typing import Any

class ConsoleFormatter:

    COLORS = {
        "HEADER":    "\033[95m",
        "BLUE":      "\033[94m",
        "CYAN":      "\033[96m",
        "GREEN":     "\033[92m",
        "YELLOW":    "\033[93m",
        "RED":       "\033[91m",
        "RESET":     "\033[0m",
        "BOLD":      "\033[1m",
        "UNDERLINE": "\033[4m",
    }

    @classmethod
    def print_colored(cls, text: str, color_key: str, bold: bool = False) -> None:
        color = cls.COLORS.get(color_key.upper(), cls.COLORS["RESET"])
        bold_tag = cls.COLORS["BOLD"] if bold else ""
        print(f"{bold_tag}{color}{text}{cls.COLORS['RESET']}")

    @classmethod
    def format_field(cls, label: str, value: Any, color_key: str = "CYAN") -> str:
        color = cls.COLORS.get(color_key.upper(), cls.COLORS["RESET"])
        return f"{cls.COLORS['BOLD']}{label}:{cls.COLORS['RESET']} {color}{value}{cls.COLORS['RESET']}"
