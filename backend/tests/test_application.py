"""Real PostgreSQL/API integration tests. Requires an isolated empty test DB."""
import json
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

from database import execute_query, init_db
from main import health


class HealthTests(unittest.TestCase):
    def test_database_failure_returns_503_without_secret(self):
        with patch('main.execute_query', side_effect=RuntimeError('secret connection details')):
            response = health()
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b'secret', response.body)


class ApplicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'main:app',
                                       '--host', '127.0.0.1', '--port', '18000'])
        cls.addClassCleanup(cls.stop_server)
        for _ in range(60):
            try:
                cls.request('GET', '/health')
                return
            except (OSError, urllib.error.URLError):
                if cls.server.poll() is not None:
                    raise RuntimeError('Backend exited during startup')
                time.sleep(0.5)
        raise RuntimeError('Backend did not become healthy')

    @classmethod
    def stop_server(cls):
        cls.server.terminate()
        cls.server.wait(timeout=15)

    @staticmethod
    def request(method, path, data=None):
        request = urllib.request.Request(
            'http://127.0.0.1:18000' + path,
            data=json.dumps(data).encode() if data is not None else None,
            headers={'Content-Type': 'application/json'}, method=method)
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response)

    def test_health_and_seed_are_idempotent(self):
        self.assertEqual(self.request('GET', '/health'),
                         {'status': 'healthy', 'database': 'connected'})
        before = execute_query('SELECT * FROM known_disease ORDER BY id')
        self.assertEqual(len(before), 4)
        init_db()
        self.assertEqual(execute_query('SELECT * FROM known_disease ORDER BY id'), before)

    def test_patient_caretaker_observation_alert_and_cascade(self):
        patient = self.request('POST', '/api/patients/',
                               {'first_name': 'Integration', 'last_name': 'Test', 'age': 70})
        patient_id = patient['id']
        self.addCleanup(lambda: self.request('DELETE', f'/api/patients/{patient_id}'))
        self.assertEqual(self.request('GET', f'/api/patients/{patient_id}'), patient)
        self.assertIn(patient, self.request('GET', '/api/patients/'))
        caretaker = self.request('POST', '/api/caretakers/',
                                 {'patient_id': patient_id, 'first_name': 'Test',
                                  'last_name': 'Nurse', 'role': 'nurse'})
        self.assertIn(caretaker, self.request('GET', f'/api/caretakers/{patient_id}'))
        self.assertEqual(self.request('GET', f'/api/alerts/{patient_id}'), [])
        for _ in range(3):
            self.request('POST', '/api/logs/',
                         {'patient_id': patient_id, 'caretaker_id': caretaker['id'],
                          'symptom_name': 'dizziness', 'severity': 4, 'notes': 'test'})
        logs = self.request('GET', f'/api/logs/{patient_id}')
        self.assertEqual(len(logs), 3)
        self.assertEqual(logs[0]['caretaker_name'], 'Test')
        alerts = self.request('GET', f'/api/alerts/{patient_id}')
        self.assertEqual(alerts[0]['disease_name'], 'Cardiovascular')
        self.assertEqual(alerts[0]['frequency'], 3)
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request('POST', '/api/logs/', {'patient_id': patient_id})
        self.assertEqual(error.exception.code, 422)
        self.request('DELETE', f"/api/caretakers/{caretaker['id']}")
        self.assertEqual(self.request('GET', f'/api/logs/{patient_id}'), [])
        self.request('DELETE', f'/api/patients/{patient_id}')
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request('GET', f'/api/patients/{patient_id}')
        self.assertEqual(error.exception.code, 404)
