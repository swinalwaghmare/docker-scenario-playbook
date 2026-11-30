FROM ubuntu:latest
ENV THEENV="bar"
RUN echo $THEENV
CMD ["env"]