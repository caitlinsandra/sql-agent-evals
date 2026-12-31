pipeline {
    agent any

    triggers {
        pollSCM('H/5 * * * *')
    }

    environment {
        PYTHON = '/Library/Frameworks/Python.framework/Versions/3.13/bin/python3'
    }

    options {
        skipDefaultCheckout(true)
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Environment Setup') {
            steps {
                sh '''
                    $PYTHON --version
                    $PYTHON -m venv .venv
                '''
            }
        }

        stage('Install Dependencies') {
            steps {
                sh '''
                    .venv/bin/python -m pip install --upgrade pip
                    .venv/bin/python -m pip install -r requirements.txt
                '''
            }
        }

        stage('Run Tests') {
            steps {
                sh '''
                    rm -rf test-reports
                    .venv/bin/python -m xmlrunner discover -v -o test-reports
                '''
            }
        }
    }

    post {
        always {
            junit 'test-reports/*.xml'
            echo 'Pipeline execution completed.'
        }
        success {
            echo 'All automated tests passed!'
        }
        failure {
            echo 'Pipeline failed. Check console output.'
        }
    }
}