// SPDX-License-Identifier: AGPL-3.0-only
#include "include/pulse.hpp"
#include "include/forge.hpp"
#include "include/seam.hpp"
#include "include/cell.hpp"
#include <new>
#include <cmath>

struct Brain {
    pulse::Machine pulse{};
    forge::Machine forge{};
    seam::Machine seam{}; // те же 56 инструкций, что в full.flow
    bogom::Cell<> cell{};
};
static int delta(int d) {
    if(!d)return 0;
    const int m=std::abs(d);
    if(m>64)return 7;
    return (d<0?3:0)+(m<=4?1:m<=16?2:3);
}
extern "C" {
Brain* bi_new(){return new(std::nothrow) Brain{};}
void bi_delete(Brain* b){delete b;}
int bi_size(){return sizeof(Brain);}
// Следующее измерение поступает только в режиме подтверждения.
// Для предварительного прогноза не продвигаем внутренние часы Forge.
int bi_step(Brain* b,int u,int v,int last,int earlier,int scale,int target,int* out){
    if(!b||!out||u<0||u>7||v<0||v>7||last<0||last>7||earlier<0||earlier>7||
       scale<0||scale>1024||target < -1||target>1024)return -1;
    auto step=[&](Brain& m){
        const std::array<int,4> x{u,v,last,earlier};
        const float input=scale/1024.f;
        out[0]=m.pulse.predict(x);
        out[1]=m.forge.predict(x);
        out[2]=m.seam.predict(x);
        out[3]=delta(int(std::lround(1024*m.cell.predict(input,0)))-scale);
        if(target>=0){
            int y=delta(target-scale);
            m.pulse.learn(x,y);m.forge.learn(x,y);m.seam.learn(x,y);
            m.cell.learn(input,0,target/1024.f);
            return y;
        }
        return -1;
    };
    if(target>=0)return step(*b);
    Brain preview=*b;
    step(preview);
    return 8;
}
}
