FROM ubuntu:22.04

WORKDIR  /app

COPY app.py /app/

# Experiment 4
COPY config/ /app/config/
COPY config /app/

COPY *.txt /app/docs/

# Experiment 3
COPY notes.txt /app/

ADD archive.tar.gz /app/extracted/ 

# Experiment 1
COPY archive-copy.tar.gz /app/extracted/ 

# Experiment 2
ADD archive.zip /app/

RUN apt-get update 