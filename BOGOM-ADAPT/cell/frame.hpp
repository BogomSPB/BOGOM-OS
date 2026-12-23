// SPDX-License-Identifier: AGPL-3.0-only
#pragma once
#include <array>
#include <algorithm>
namespace bogom {
// Однократная калибровка по близким x. Оцениваем коэффициент при parent
// после вычитания среднего внутри каждого участка. Без тестовых ответов.
struct Frame {
    struct Bin { double p=0,y=0,pp=0,py=0; unsigned n=0; };
    std::array<Bin,16> bins{};
    void add(float x,float parent,float measured) {
        auto& b=bins[std::min(15u,static_cast<unsigned>(16*x))];
        b.p+=parent;
        b.y+=measured;
        b.pp+=double(parent)*parent;
        b.py+=double(parent)*measured;
        b.n++;
    }
    int choose() const {
        double covariance=0,variance=0;
        for(const auto& b:bins) if(b.n>1) {
            covariance+=b.py-b.p*b.y/b.n;
            variance+=b.pp-b.p*b.p/b.n;
        }
        // При почти неизменном parent информация о системе отсчёта отсутствует.
        if(variance<.001) return -1;
        return covariance>=.5*variance?1:0;
    }
};
}
