{#- Inverse document frequency of an ingredient (docs/SCORING.md): idf = ln(N / df),
    N = searchable products, df = searchable products containing the ingredient.
    No floor: an ingredient found everywhere (aqua) carries almost no information, which
    is the point. Ingredients below idf_min_product_count get 0 (see dbt_project.yml).
    Decimal, like the position weight, so that sums stay exact and order-free. -#}
{% macro inci_idf(product_count_column, product_total_column) -%}
    cast(
        case
            when {{ product_count_column }} < {{ var('idf_min_product_count') }} then 0
            else ln(cast({{ product_total_column }} as double) / {{ product_count_column }})
        end
        as decimal(18, 12)
    )
{%- endmacro %}

{#- Position x rarity weight: w(p) x idf ^ idf_power (idf_power = 0.5 by default). -#}
{% macro rarity_weight(weight_column, idf_column) -%}
    cast(
        {{ weight_column }} * pow(cast({{ idf_column }} as double), {{ var('idf_power') }})
        as decimal(18, 12)
    )
{%- endmacro %}
