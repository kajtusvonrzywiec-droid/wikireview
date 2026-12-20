web: gunicorn --no-control-socket --bind 0.0.0.0:8000 --workers 1 --threads 4 --timeout 120 'server:create_app()'
sync: python sync_queue.py
archive: python archive_stats.py
backup: python backup_wr.py create --replica
privacy-maintenance: python privacy_wr.py retention
signals: python queue_signals_wr.py
