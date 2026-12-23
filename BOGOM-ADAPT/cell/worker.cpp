// SPDX-License-Identifier: AGPL-3.0-only
#include "cell.hpp"
#include "frame.hpp"
#include <iostream>
#include <iomanip>
#include <string>
using namespace std;
static bool scalar(float &v, float lo=-8, float hi=8) {
    return bool(cin >> v) && isfinite(v) && lo<=v && v<=hi;
}
// Локальный протокол. Наблюдения, веса и запросы передаются как числа.
// Ни одного сетевого вызова или пути к файлу в этом процессе нет.
int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    cout<<setprecision(9);
    bogom::Cell<> cell;
    string op;
    while(cin>>op) {
        float x,p,y,d,threshold;
        if(op=="frame") {
            unsigned count=0;
            if(!(cin>>count) || count==0 || count>128) return 2;
            bogom::Frame frame;
            for(unsigned i=0;i<count;++i) {
                if(!scalar(x,0,1)||!scalar(p)||!scalar(y)) return 2;
                frame.add(x,p,y);
            }
            cout<<frame.choose()<<'\n';
        } else if(op=="load") {
            for(auto& v:cell.value) if(!scalar(v,-32,32)) return 2;
            for(auto& v:cell.mass) if(!scalar(v,0,1e8f)) return 2;
            cell.output={};
        } else if(op=="save") {
            for(auto v:cell.value) cout<<v<<' ';
            for(auto v:cell.mass) cout<<v<<' ';
            cout<<'\n';
        } else if(op=="train") {
            if(!scalar(x,0,1)||!scalar(p)||!scalar(y)) return 2;
            cell.learn(x,p,y);
        } else if(op=="predict") {
            if(!scalar(x,0,1)||!scalar(p)) return 2;
            cout<<cell.predict(x,p)<<'\n';
        } else if(op=="event") {
            if(!scalar(x,0,1)||!scalar(p)||!scalar(d,0)||!scalar(threshold)) return 2;
            bool notify=cell.emit(x,p,d,threshold,64);
            cout<<notify<<' '<<cell.output.last<<'\n';
        } else if(op=="inverse") {
            if(!scalar(y)||!scalar(d,0)||!scalar(p)) return 2;
            auto answer=cell.inverse(y,d,p);
            cout<<answer.size;
            for(size_t i=0;i<answer.size;i++)
                cout<<' '<<answer.ranges[i].lo<<' '<<answer.ranges[i].hi;
            cout<<'\n';
        } else return 2;
    }
    return cin.eof()?0:2;
}
