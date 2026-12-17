"""Test predictive endpoints"""
import os
import requests

# Login with form data - OAuth2 password grant format
login = requests.post('http://localhost:8003/api/auth/login', 
                      data={'username': os.environ['TEST_USERNAME'], 'password': os.environ['TEST_PASSWORD']})
print(f"Login: {login.status_code}")

if login.status_code == 200:
    token = login.json().get('access_token')
    headers = {'Authorization': f'Bearer {token}'}
    
    # Test benchmark-comparison
    print("\n=== Testing benchmark-comparison ===")
    resp = requests.get('http://localhost:8003/api/predictive/benchmark-comparison/10001', headers=headers)
    print(f"Status: {resp.status_code}")
    if resp.status_code != 200:
        print(f"Error: {resp.text[:1000]}")
    else:
        print("OK!")
    
    # Test care-gaps
    print("\n=== Testing care-gaps ===")
    resp2 = requests.get('http://localhost:8003/api/predictive/care-gaps/10001', headers=headers)
    print(f"Status: {resp2.status_code}")
    if resp2.status_code != 200:
        print(f"Error: {resp2.text[:1000]}")
    else:
        print("OK!")
else:
    print(f"Login failed: {login.text}")
