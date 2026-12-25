{# People spell the same tag in different ways. The first match wins. #}
{% macro team_from_tags(tags) %}
lower(coalesce({{ tags }}['team'], {{ tags }}['Team'], {{ tags }}['cost-center']))
{% endmacro %}
