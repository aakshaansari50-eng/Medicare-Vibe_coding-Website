"""
Package initialization for myproject.
Configures PyMySQL to work as Django's MySQLdb driver and ensures
compatibility with both MySQL 8.x and XAMPP's MariaDB 10.4.x.
"""
import pymysql

# Tell Django that PyMySQL satisfies the mysqlclient >= 2.2.1 requirement.
pymysql.version_info = (2, 2, 1, "final", 0)
pymysql.install_as_MySQLdb()

# Django 6.1 expects MariaDB >= 10.11 by default. XAMPP on Windows often
# ships MariaDB 10.4, so adjust the minimum version and version-gated features
# when connected to an older MariaDB server.
from django.db.backends.mysql.features import DatabaseFeatures


@property
def _compatible_min_db_version(self):
    if self.connection.mysql_is_mariadb:
        return (10, 4)
    return (8, 0)


@property
def _compatible_can_return_columns(self):
    return self.connection.mysql_is_mariadb and self.connection.mysql_version >= (10, 5)


@property
def _compatible_has_native_uuid(self):
    return self.connection.mysql_is_mariadb and self.connection.mysql_version >= (10, 7)


DatabaseFeatures.minimum_database_version = _compatible_min_db_version
DatabaseFeatures.can_return_columns_from_insert = _compatible_can_return_columns
DatabaseFeatures.has_native_uuid_field = _compatible_has_native_uuid
