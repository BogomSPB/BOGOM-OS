#!/bin/sh
set -eu
cd "$(dirname "$0")"
case "$(uname -s)" in
  Darwin)
    # Оба режима macOS используют один файл, включая запуск через Rosetta.
    exec "${CXX:-c++}" -arch arm64 -arch x86_64 -std=c++17 -O3 -ffp-contract=off -Wall -Wextra -Werror -fPIC -dynamiclib native.cpp -o "$1" ;;
  *) exec "${CXX:-c++}" -std=c++17 -O3 -ffp-contract=off -Wall -Wextra -Werror -fPIC -shared native.cpp -o "$1" ;;
esac
