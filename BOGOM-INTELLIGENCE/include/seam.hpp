// SPDX-License-Identifier: AGPL-3.0-only
#pragma once
#include <array>
#include <cstdint>
#include <algorithm>
#include <string_view>

namespace seam {
using U32=std::uint32_t;
using Byte=std::uint8_t;
using Input=std::array<int,4>;
constexpr int WIDTH=9, MOVES=1+3*WIDTH, LINES=56;
constexpr int CELLS=1+9*8+6*8+36*64+4*512;
constexpr std::string_view fields="abcdpABCD";
constexpr U32 all=(1u<<MOVES)-1;
constexpr U32 now=(1u<<13)-1;
constexpr U32 flag=1u<<31;

struct Line {
    U32 moves=0;
    int start=0;
    Byte size=0;
    Byte f[3]{};
    bool gap=false;
    int address(const Byte* row) const {
        if(gap) return start+((8+row[f[0]]-row[f[1]])&7);
        int v=0;
        for(int i=0;i<size;i++)v=8*v+row[f[i]];
        return start+v;
    }
};
struct Program {
    std::array<Line,LINES> lines{};
    int count=0,used=0;
    bool add(Line l) {
        if(count>=LINES || !l.moves || l.size>3 || (l.gap&&l.size!=2) ||
           (l.moves&~all)) return false;
        for(int i=0;i<l.size;++i)if(l.f[i]>=WIDTH)return false;
        int n=l.gap?8:1<<(3*l.size);
        if(used+n>CELLS)return false;
        l.start=used;
        lines[count++]=l;
        used+=n;
        return true;
    }
    static Program make(bool transfer=true,bool history=true) {
        Program p;
        const U32 moves=!transfer?1u:(history?all:now);
        const Byte k=history?9:4;
        p.add({moves,0,0,{},false});
        for(Byte i=0;i<k;++i)p.add({moves,0,1,{i},false});
        for(Byte i=0;i<4;++i)for(Byte j=i+1;j<4;++j)
            p.add({moves,0,2,{i,j},true});
        for(Byte i=0;i<k;++i)for(Byte j=i+1;j<k;++j)
            p.add({moves,0,2,{i,j},false});
        for(Byte i=0;i<4;++i)for(Byte j=i+1;j<4;++j)for(Byte t=j+1;t<4;++t)
            p.add({moves,0,3,{i,j,t},false});
        return p;
    }
};

// Одна запись хранит прошлое событие и два свидетельства того, какие
// способы переноса действительно сработали при совпадении условий.
struct Memory { U32 event=0,last=0,twice=0; };
struct Work { int pos=0; U32 agrees[8]{}; };
struct Machine {
    Program program;
    std::array<Memory,CELLS> memory{};
    std::array<std::array<std::uint16_t,MOVES>,LINES> strength{};
    std::array<Work,LINES> work{};
    Byte row[WIDTH]{};
    int best_line=-1,best_move=-1,margin=0;
    Machine():program(Program::make()){}
    explicit Machine(const Program& p):program(p){}
    int predict(const Input& x) {
        for(int i=0;i<4;++i)row[i]=Byte(x[i]);
        int winner=row[4],top=-1;
        int strongest[8]{};
        best_line=best_move=-1;
        for(int h=0;h<program.count;++h) {
            const Line& l=program.lines[h];
            Work& w=work[h];
            w={};
            w.pos=l.address(row);
            const auto& m=memory[w.pos];
            if(!(m.event&flag))continue;
            const int prior=(m.event>>27)&7;
            auto propose=[&](int j,int y) {
                const U32 bit=1u<<j;
                if(!(l.moves&bit))return;
                w.agrees[y]|=bit;
                const int global=strength[h][j];
                const int local=((m.last&bit)!=0)+((m.twice&bit)!=0);
                const int score=global*5+local*std::min(global,160);
                strongest[y]=std::max(strongest[y],score);
                if(score>top) {
                    top=score;
                    winner=y;
                    best_line=h;
                    best_move=j;
                }
            };
            propose(0,prior);
            if(l.moves==1)continue;
            for(int i=0;i<WIDTH;++i) {
                int old=(m.event>>(3*i))&7;
                int change=row[i]-old;
                propose(3*i+1,(prior+8+change)&7);
                propose(3*i+2,(prior+8-change)&7);
                propose(3*i+3,prior^old^row[i]);
            }
        }
        int competitor=0;
        for(int v=0;v<8;++v)if(v!=winner)competitor=std::max(competitor,strongest[v]);
        margin=std::max(0,top-competitor);
        return winner;
    }
    void learn(const Input&,int y) {
        U32 packed=flag|(U32(y)<<27);
        for(int i=0;i<WIDTH;++i)packed|=U32(row[i])<<(3*i);
        for(int h=0;h<program.count;++h) {
            const Work& w=work[h];
            Memory& m=memory[w.pos];
            U32 hits=w.agrees[y];
            if(m.event&flag) {
                // На каждом подтверждении сокращаем разрыв с 1024 на 1/16.
                // Противоречие так же приближает счёт к нулю.
                for(U32 bits=program.lines[h].moves;bits;bits&=bits-1) {
                    const int j=__builtin_ctz(bits);
                    auto& s=strength[h][j];
                    s=std::uint16_t((15*s+((hits>>j&1)<<10)+8)>>4);
                }
            }
            m={packed,hits,m.last&hits};
        }
        row[4]=Byte(y);
        for(int i=0;i<4;++i)row[i+5]=row[i];
    }
};
struct Copy:Machine {Copy():Machine(Program::make(false,true)){}};
struct Present:Machine {Present():Machine(Program::make(true,false)){}};
static_assert(sizeof(Machine)<=65536);
}
