import requests


def fetch_status(url):
    response = requests.get(url, timeout=5)
    return response.status_code


def main():
    status = fetch_status("https://example.com")
    print(f"Status: {status}")


if __name__ == "__main__":
    main()
