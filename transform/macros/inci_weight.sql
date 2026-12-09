{#- Position weight of an ingredient (docs/SCORING.md): w(p) = max(1 / sqrt(p), w_min).
    INCI lists are in decreasing concentration above 1 %; below, order is free, hence
    the constant floor w_min on the tail of the list.
    Cast to decimal: sums of decimals are exact, so J no longer depends on the order in
    which DuckDB adds the weights in parallel (with doubles, two identical formulas
    could get J = 1.0000000000000004 on one run and 1 on the next, and tied neighbours
    could swap ranks). 12 decimals are far below any meaningful difference. -#}
{% macro inci_weight(position_column) -%}
    cast(greatest(1.0 / sqrt({{ position_column }}), {{ var('w_min') }}) as decimal(18, 12))
{%- endmacro %}
