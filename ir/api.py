from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from .config import ROOT, INDEX, client
from . import search as engine

# Create the web API.
app = FastAPI(title='Reuters Spatio-Temporal Search', version='1.0')


# Run a search function and return a clear HTTP error if it fails.
def invoke(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    except Exception as error:
        raise HTTPException(503, f'{type(error).__name__}: {error}') from error


# Serve the web interface.
@app.get('/')
def home():
    return FileResponse(ROOT / 'web/index.html')


# Get the number of indexed documents.
def document_count():
    result = client().count(index=INDEX)
    return {'documents': result['count']}


@app.get('/health')
def health():
    return invoke(document_count)


# Return title suggestions.
@app.get('/autocomplete')
def autocomplete(q: str = ''):
    return invoke(engine.autocomplete, q)


# Search by text, time and place using the selected ranking variant.
@app.get('/search')
def search(
    text: str = '',
    temporal: str = '',
    place: str = '',
    reference: str = '1987-10-20',
    variant: str = Query('D', pattern='^[ABCD]$'),
    size: int = Query(10, ge=1, le=100),
):
    return invoke(engine.search, text, temporal, place, reference, variant, size)


# Return the most mentioned places.
@app.get('/analytics/places')
def places():
    return invoke(engine.top_places)


# Return the daily document counts.
@app.get('/analytics/timeline')
def timeline(
    text: str = '',
    temporal: str = '',
    place: str = '',
    reference: str = '1987-10-20',
):
    return invoke(engine.histogram, text, temporal, place, reference)
