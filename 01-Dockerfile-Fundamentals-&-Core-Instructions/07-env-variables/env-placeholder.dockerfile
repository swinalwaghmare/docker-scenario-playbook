FROM ubuntu:latest
RUN echo $THEENV
CMD ["env"]