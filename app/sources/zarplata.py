from app.sources.hhlike import zarplata as _source

NAME = _source.name


def search(*args, **kwargs):
    return _source.search(*args, **kwargs)
