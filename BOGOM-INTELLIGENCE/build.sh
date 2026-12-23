#!/bin/sh
set -eu
cd "$(dirname "$0")"
case "$(uname)" in
 Darwin) shared=-dynamiclib ;;
 *) shared=-shared ;;
esac
c++ -std=c++17 -O3 -Wall -Wextra -Werror -fPIC "$shared" native.cpp -o "$1"
