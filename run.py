from estimator.app import create_app

app = create_app(seed=True)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=False)
