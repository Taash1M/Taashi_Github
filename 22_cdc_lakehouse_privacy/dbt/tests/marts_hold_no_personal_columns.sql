select table_name, column_name
from information_schema.columns
where column_name in ('email', 'full_name', 'phone')
