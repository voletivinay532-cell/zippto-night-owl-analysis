.PHONY: all download pipeline sample test app docker

all: pipeline

download:
	python -m zippto.download

pipeline:
	PYTHONPATH=src python -m zippto.pipeline --download

sample:
	python scripts/make_sample.py --data-dir data/raw --out-dir data/sample

test:
	PYTHONPATH=src python -m pytest tests -q

app:
	PYTHONPATH=src streamlit run app.py

docker:
	docker build -t zippto-night-owl .
	docker run --rm -p 8501:8501 zippto-night-owl
