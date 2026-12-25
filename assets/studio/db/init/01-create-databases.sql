-- 创建 n8n 独立数据库（仅首次初始化数据卷时执行）
SELECT 'CREATE DATABASE n8n'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'n8n')\gexec
