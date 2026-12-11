# Build the SE373 report. Output: build/main.pdf
.PHONY: all pdf watch clean distclean

all: pdf

pdf:
	latexmk

watch:
	latexmk -pvc -view=none

clean:
	latexmk -c

distclean:
	rm -rf build
