FROM ghcr.io/hkuds/lightrag:latest

COPY docker/lightrag/patch_graph_routes.py /tmp/patch_graph_routes.py

RUN python /tmp/patch_graph_routes.py && rm -f /tmp/patch_graph_routes.py
