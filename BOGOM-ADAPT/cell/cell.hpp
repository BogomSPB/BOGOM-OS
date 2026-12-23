// SPDX-License-Identifier: AGPL-3.0-only
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace bogom {
// x — локальная команда [0,1], parent и y — координаты в общей системе.
// Входы проверяет граница модуля. Внутренний цикл не выделяет память.
struct Event {
    float last = 0;
    unsigned age = 0;
    bool valid = false;
    bool push(float value, float delta, float edge, unsigned heartbeat) {
        if (!valid || std::abs(value-last) >= delta ||
            ((value >= edge) != (last >= edge)) || ++age >= heartbeat) {
            last = value;
            age = 0;
            valid = true;
            return true;
        }
        return false;
    }
};

struct Range { float lo, hi; };
template<std::size_t N=12> struct Cell {
    static_assert(N>=2);
    // Веса и накопленное участие опорных точек. mass — не вероятность.
    std::array<float,N> value{}, mass{};
    Event output{};
    struct Index { std::size_t i; float t; };
    static Index locate(float x) {
        const float u = x * (N-1);
        const auto i = std::min(static_cast<std::size_t>(u),N-2);
        return {i,u-i};
    }
    float predict(float x,float parent) const {
        const auto [i,t] = locate(x);
        return parent + ((1-t)*value[i] + t*value[i+1]);
    }
    // Локальная нормированная поправка. Для точно измеренной опорной
    // точки и отсутствия промежуточных входов сводится к среднему.
    float learn(float x,float parent,float y) {
        const auto [i,b] = locate(x);
        const float a=1-b, previous=parent+(a*value[i]+b*value[i+1]);
        const float step=(y-previous)/((a*a+b*b)*(1+a*mass[i]+b*mass[i+1]));
        value[i] += step*a;
        value[i+1] += step*b;
        mass[i] += a*a;
        mass[i+1] += b*b;
        return previous;
    }
    bool emit(float x,float parent,float delta,float edge,unsigned heartbeat) {
        return output.push(predict(x,parent),delta,edge,heartbeat);
    }
    // Обратный запрос к прогнозу, без заполнения дыр между ветвями.
    // Данные обоих концов должны участвовать в обучении. Для узлов с
    // нулевой массой пропускается весь отрезок.
    struct Answer { std::array<Range,N-1> ranges{}; std::size_t size=0; };
    Answer inverse(float target,float tolerance,float parent,float min_mass=1) const {
        Answer out;
        const float l=target-parent-tolerance, h=target-parent+tolerance;
        for(std::size_t i=0;i<N-1;++i) {
            if(mass[i]<min_mass || mass[i+1]<min_mass) continue;
            const float a=value[i], b=value[i+1];
            if(std::max(a,b)<l || std::min(a,b)>h) continue;
            float left=0, right=1;
            if(a!=b) {
                const float p=(l-a)/(b-a), q=(h-a)/(b-a);
                left=std::max(0.f,std::min(p,q));
                right=std::min(1.f,std::max(p,q));
            }
            const float lo=(i+left)/(N-1), hi=(i+right)/(N-1);
            if(out.size && out.ranges[out.size-1].hi>=lo)
                out.ranges[out.size-1].hi=hi;
            else out.ranges[out.size++]={lo,hi};
        }
        return out;
    }
};
} // namespace bogom
