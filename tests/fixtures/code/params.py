"""Parameters: every kind counts, self and cls included. Parsed, never run."""


def none_0():
    pass


def all_kinds_5(a, /, b, *args, c, **kwargs):
    pass


def defaults_and_keyword_only_3(a, b=1, *, c):
    pass


class Holder:
    def method_2(self, x):
        pass

    @classmethod
    def factory_1(cls):
        pass


double = lambda x: x * 2
