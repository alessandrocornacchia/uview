#/bin/bash

set -a
source .env
set +a

cd ~/uview/usecases/kubernetes
./deploy-microservices.sh $APP $BUILD_NAME --down