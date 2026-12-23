#pragma once

#include <array>
#include <cstdint>

namespace forge {

struct Machine {
private:
    using U = std::uint64_t;
    using I = std::uint32_t;
    using H = std::uint16_t;
    using B = std::uint8_t;
    using Input = std::array<int, 4>;

    // Три разряда сразу для 64 событий. Справа находится сегодняшний разряд.
    struct Line {
        U a, b, c;
        static Line constant(I n) {
            return {U(0)-(n&1), U(0)-((n>>1)&1), U(0)-((n>>2)&1)};
        }
        static Line digit(I n) { return {n&1, (n>>1)&1, (n>>2)&1}; }
        Line advance() const { return {a<<1, b<<1, c<<1}; }
        Line delay(int n) const { return {a>>n, b>>n, c>>n}; }
        I now() const { return I(a&1) | I(b&1)*2 | I(c&1)*4; }
        Line operator&(Line y) const { return {a&y.a,b&y.b,c&y.c}; }
        Line operator|(Line y) const { return {a|y.a,b|y.b,c|y.c}; }
        Line operator^(Line y) const { return {a^y.a,b^y.b,c^y.c}; }
        Line operator+(Line y) const {
            U p=a&y.a, q=(b&y.b)|(p&(b^y.b));
            return {a^y.a, b^y.b^p, c^y.c^q};
        }
        Line operator-(Line y) const {
            U p=~a&y.a, q=(~b&y.b)|(p&~(b^y.b));
            return {a^y.a, b^y.b^p, c^y.c^q};
        }
        Line twice() const { return {0,a,b}; }
        Line operator*(Line y) const {
            U p=b&y.a, q=a&y.b;
            return {a&y.a, p^q, (c&y.a)^(b&y.b)^(a&y.c)^(p&q)};
        }
        U less(Line y) const {
            U p=(~b&y.b)|(~(b^y.b)&~a&y.a);
            return (~c&y.c)|(~(c^y.c)&p);
        }
        U equal(Line y) const { return ~((a^y.a)|(b^y.b)|(c^y.c)); }
        Line replace(U mask, Line y) const {
            return *this ^ ((*this ^ y) & Line{mask,mask,mask});
        }
    };
    static int bits(U z) {
#if defined(__GNUC__) || defined(__clang__)
        return __builtin_popcountll(z);
#else
        z -= (z>>1)&0x5555555555555555ULL;
        z = (z&0x3333333333333333ULL)+((z>>2)&0x3333333333333333ULL);
        return int((((z+(z>>4))&0x0f0f0f0f0f0f0f0fULL)*0x0101010101010101ULL)>>56);
#endif
    }

    struct Trace {
        U tried, hit;
        void note(B cell, I y) {
            tried=(tried<<1)|(cell!=0);
            hit=(hit<<1)|((cell!=0)&&((cell&7)==y));
        }
    };
    // У некоторых программ последний шаг — подстановка по уже встречавшемуся адресу.
    template<int N> struct Book {
        Trace trace;
        B cells[N];
        void learn(I key, I y) {
            B& cell=cells[key];
            trace.note(cell,y);
            cell=B(8+y);
        }
    };

    static constexpr int simple=560, keep=32, limit=simple+keep;
    struct Plan { H left, right; B op, shift; };
    struct Entry { Plan p; int merit; };
    Line input[4]{}, answers{}, phase{}, target{};
    U active=0, record=0, lastScore=0;
    I stamp=0, state=170173u, packedTarget=0;
    int guess=0, n=0, fixed=0;
    I age=0;
    Entry bank[keep]{}, born[4]{};
    int used=0;
    Book<8> remap[simple]{};
    Book<64> pair[55]{};
    Book<512> triple[4]{};
    Book<4096> whole{};
    I shortHistory[simple]{};
    Line expr[limit]{};
    U hits[limit]{};
    B cost[limit]{};
    H index[4096]{};
    int best[8]{}, votes[8]{};
    int armer=0, armScore=0, full=0;

    I roll() {
        state=state*1664525u+1013904223u;
        return state>>8;
    }
    void emit(Line v, int price) {
        expr[n]=v;
        cost[n]=B(price);
        ++n;
    }
    // Короткие фрагменты перечисляются заново. Номер означает операцию,
    // поэтому более длинная программа может хранить только номера фрагментов.
    void alphabet() {
        n=0;
        for (auto v:input) emit(v,0);
        emit(answers,1);
        emit(answers.delay(1),2);
        emit(phase,3);
        for (auto v:input) emit(v.delay(1),2);
        emit(answers.delay(2),3);
        for (int d=2;d<=5;++d) for (auto v:input) emit(v.delay(d),4);
        for (int d=3;d<16;++d) emit(answers.delay(d),4);
        for (int z=0;z<8;++z) emit(Line::constant(z),1);
        for (int i=0;i<7;++i) {
            Line x=expr[i];
            int p=3+cost[i];
            emit(x.twice(),p); emit(x+x.twice(),p+2);
            emit(Line{x.b,x.c,0},p); emit(Line{x.c,x.a,x.b},p+1);
            emit(Line{x.a,0,0},p); emit(Line{x.c,0,0},p);
            emit(Line{x.a,x.b,0},p); emit(Line{}-x,p);
        }
        for (int i=0;i<6;++i) for (int j=0;j<i;++j) {
            Line x=expr[j], y=expr[i];
            int p=3+cost[i]+cost[j];
            U lt=x.less(y);
            emit(x+y,p); emit(x-y,p); emit(y-x,p); emit(x^y,p);
            emit(x&y,p); emit(x|y,p); emit(x*y,p);
            emit(y.replace(lt,x),p); emit(x.replace(lt,y),p);
            emit((x-y).replace(lt,y-x),p+1);
            emit(Line{x.equal(y),0,0},p); emit(Line{lt,0,0},p); emit(Line{y.less(x),0,0},p);
            emit(x+y.twice(),p+3); emit(y+x.twice(),p+3);
            emit(x-y.twice(),p+3); emit(y-x.twice(),p+3);
            emit(x+y+y.twice(),p+4); emit(y+x+x.twice(),p+4);
            emit(x-y-y.twice(),p+4); emit(y-x-x.twice(),p+4);
            Line half{(x^y).b,(x^y).c,0};
            emit((x&y)+half,p+2);
        }
        for (int i=0;i<6;++i) for (int j=6;j<11;++j) {
            Line x=expr[i], y=expr[j];
            emit(x+y,6); emit(x-y,6); emit(x^y,6);
        }
        for (int i=0;i<4;++i) {
            Line x=input[i], y=expr[i+7];
            emit(y-x,6); emit(y*x,6);
            emit(x+expr[11],7); emit(x^expr[11],7);
        }
        fixed=n;
    }
    static Line op(Line a, Line b, int code) {
        switch (code) {
        case 0: return a+b;
        case 1: return a-b;
        case 2: return a^b;
        case 3: return a*b;
        case 4: return a&b;
        case 5: return a|b;
        case 6: return b.replace(a.less(b),a);
        default: return a.replace(a.less(b),b);
        }
    }
    static Line adjust(Line v, int op, I k) {
        if (!k) return v;
        return op==2 ? v^Line::constant(k) : v+Line::constant(k);
    }
    int price(Plan p) const {
        return cost[p.left]+cost[p.right]+4+(p.shift?3:0);
    }
    static int weight(U z) { return 2*bits(z)+3*bits(z&0xffff); }
    int mark(U ok) const {
        return weight(ok)+3*bits(ok&31);
    }
    void vote(int value,int score) {
        if (score>best[value]) { best[value]=score; votes[value]=1; }
        else if (score==best[value]) ++votes[value];
    }
    int score(int i) {
        U ok=hits[i]=expr[i].equal(target)&active;
        int s=mark(ok)-cost[i];
        vote(expr[i].now(),s);
        if (s>armScore) { armer=i; armScore=s; }
        return s;
    }
    template<int N>
    void consult(const Book<N>& book,I key,int price) {
        B cell=book.cells[key];
        if (!cell) return;
        int tried=mark((book.trace.tried&record)<<1);
        int ok=mark((book.trace.hit&record)<<1);
        // Для незнакомых адресов используем оценку точности по знакомым.
        int merit=ok+(full-tried)*(ok+5)/(tried+24)-price;
        vote(cell&7,merit);
    }
    template<bool teach>
    void books(I y) {
        I a[11];
        for (int i=0;i<11;++i) a[i]=expr[i].now();
        int at=0;
        for (int i=0;i<11;++i) for (int j=0;j<i;++j) {
            I key=a[i]*8+a[j];
            if constexpr(teach) pair[at].learn(key,y);
            else consult(pair[at],key,6);
            ++at;
        }
        I all=a[0]+8*a[1]+64*a[2]+512*a[3];
        for (int i=0;i<4;++i) {
            I key=(all&((1u<<(i*3))-1))|((all>>((i+1)*3))<<(i*3));
            if constexpr(teach) triple[i].learn(key,y);
            else consult(triple[i],key,9);
        }
        if constexpr(teach) whole.learn(all,y);
        else consult(whole,all,11);
    }
    void propose(int i,int j,int code) {
        Line v=op(expr[i],expr[j],code);
        I l=shortHistory[i]&7, r=shortHistory[j]&7;
        I tail=code==0?l+r:code==1?l-r:code==2?l^r:code==3?l*r:
            code==4?l&r:code==5?l|r:code==6?(l<r?l:r):(l>r?l:r);
        I k=(code==2 ? (packedTarget^tail) : (packedTarget-tail))&7;
        Plan p{H(i),H(j),B(code),B(k)};
        v=adjust(v,code,k);
        U ok=v.equal(target)&active;
        int s=mark(ok)-price(p);
        if (s>armScore) vote(v.now(),s);
        int slot=int((v.now()^i^j)&3);
        if (s>born[slot].merit) born[slot]={p,s};
    }
    // В каждом полубайте записано одно из последних наблюдений.
    // Разности убирают неизвестное смещение из двух сопоставляемых программ.
    static I diff(I p, I q) { return ((p|0x888888u)-q)&0x777770u; }
    static I addr(I z) { return (z*2654435761u)>>20; }
    template<bool parity> void compose() {
        auto delta=[](I p) {
            if constexpr(parity) return (p^(p<<4))&0x777770u;
            else return diff(p,p<<4);
        };
        I goal=delta(packedTarget);
        for (auto& i:index) i=0;
        for (int i=fixed-1;i>=0;--i) index[addr(delta(shortHistory[i]))]=H(i+1);
        for (int i=0;i<fixed;++i) {
            I a=delta(shortHistory[i]);
            I wanted=parity ? (goal^a) : diff(goal,a);
            int j=index[addr(wanted)]-1;
            if (j>=i && delta(shortHistory[j])==wanted) propose(i,j,parity?2:0);
            if constexpr(!parity) {
                I reverse=diff(a,goal);
                int h=index[addr(reverse)]-1;
                if (h>=0 && delta(shortHistory[h])==reverse) propose(i,h,1);
            }
        }
    }
    void create() {
        for (auto& e:born) e.merit=-10000;
        if (stamp&1) compose<true>(); else compose<false>();
        for (int k=0;k<28;++k) {
            int i=roll()%fixed, j=roll()%fixed;
            if (k<12 && used) {
                Plan parent=bank[roll()%used].p;
                i=k&1?parent.left:parent.right;
            }
            if (k&2) j=roll()%11;
            propose(i,j,roll()%8);
        }
        for (auto e:born) {
            if (e.merit<0) continue;
            int k=0, j=0;
            for (;j<used;++j) {
                Plan p=bank[j].p;
                if (p.left==e.p.left && p.right==e.p.right && p.op==e.p.op && p.shift==e.p.shift) break;
                if (bank[j].merit<bank[k].merit) k=j;
            }
            if (j<used) continue;
            if (used<keep) bank[used++]=e;
            else if (e.merit>bank[k].merit) bank[k]=e;
        }
    }
    // Ищем второй фрагмент, закрывающий ошибки первого, и условие выбора.
    void split(int firstId) {
        U missing=active^hits[firstId];
        if (bits(missing)<2) return;
        int second=0, merit=-100;
        for (int i=0;i<n;++i) {
            int s=weight(hits[i]&missing)-cost[i];
            if (s>merit) { second=i; merit=s; }
        }
        if (merit<6) return;
        U first=hits[firstId], other=hits[second];
        int fee=cost[firstId]+cost[second]+8;
        if (mark(first|other)-fee<=armScore) return;
        auto test=[&](U mask) {
            U ok=first^((first^other)&mask);
            int s=mark(ok)-fee;
            if (s>armScore) vote(expr[(mask&1)?second:firstId].now(),s);
        };
        for (int i=0;i<11;++i) {
            Line v=expr[i];
            test(v.a); test(~v.a); test(v.b); test(~v.b); test(v.c); test(~v.c);
            for (int k=0;k<8;++k) {
                U mask=v.equal(Line::constant(k));
                test(mask); test(~mask);
            }
            for (int j=0;j<i;++j) {
                U mask=v.less(expr[j]);
                test(mask); test(~mask);
                mask=expr[j].less(v);
                test(mask); test(~mask);
                mask=v.equal(expr[j]);
                test(mask); test(~mask);
            }
        }
    }

public:
    int predict(const Input& x) {
        for (int i=0;i<4;++i) input[i]=input[i].advance()|Line::digit(x[i]);
        phase=phase.advance()|Line::digit(stamp);
        active=record<<1;
        target=answers.advance();
        full=mark(active);
        for (auto& b:best) b=-10000;
        armScore=-10000;
        alphabet();
        for (int i=0;i<fixed;++i) {
            score(i);
            consult(remap[i],expr[i].now(),5+cost[i]);
        }
        int simpleArm=armer;
        books<false>(0);
        for (int k=0;k<used;++k) {
            Plan p=bank[k].p;
            emit(adjust(op(expr[p.left],expr[p.right],p.op),p.op,p.shift),price(p));
            bank[k].merit=score(n-1);
        }
        if (stamp>=3) {
            if (full-armScore>4) create();
            split(armer);
            if (simpleArm!=armer) split(simpleArm);
            // Лучшее одиночное выражение иногда лишь приближает обе ветви.
            if (simpleArm>=11 && full-armScore>8) {
                int leaf=0;
                for (int i=1;i<11;++i)
                    if (mark(hits[i])-cost[i]>mark(hits[leaf])-cost[leaf]) leaf=i;
                if (mark(hits[leaf])*3>=full) split(leaf);
            }
        }
        guess=0;
        for (int i=1;i<8;++i)
            if (best[i]>best[guess] || (best[i]==best[guess]&&votes[i]>votes[guess])) guess=i;
        return guess;
    }
    void learn(const Input&, int y) {
        for (int i=0;i<fixed;++i) {
            I z=expr[i].now();
            shortHistory[i]=(shortHistory[i]<<4)|z;
            remap[i].learn(z,y);
        }
        books<true>(y);
        packedTarget=(packedTarget<<4)|I(y);
        answers=answers.advance()|Line::digit(y);
        // Оставшиеся старшие разряды служат для задержек до 16 тактов.
        record=((record<<1)|1)&((U(1)<<48)-1);
        lastScore=(lastScore<<1)|(guess==y);
        if (age>=10 && bits(lastScore&15)<=1 && bits((lastScore>>4)&255)>=6) {
            record=15;
            age=0;
        }
        ++stamp; ++age;
    }
};
static_assert(sizeof(Machine)<=65536,"forge memory limit");

} // namespace forge
