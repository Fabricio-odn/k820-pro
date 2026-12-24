"""Os shaders do teclado 3D."""
from . import modelo3d as M

COMUM = f"""
#define CORPO {M.CORPO}
#define BOTAO {M.BOTAO}
#define TELA {M.TELA}
#define LUZES {M.LUZES}
#define ARO {M.ARO}
#define CHAPA {M.CHAPA}
#define MESA {M.MESA}
const vec2 INCL = vec2({M.math.cos(M.INCLINACAO)}, {M.math.sin(M.INCLINACAO)});
const float CZ = float({M.CENTRO[2]});
const float CHAPA_Y = float({M.CHAPA_Y});
const float MESA_Y = float({M.MESA_Y});
const vec4 AREA = vec4({M.CORPO_X[0]}, {M.CORPO_Z[0]}, {M.CORPO_X[1] - M.CORPO_X[0]}, {M.CORPO_Z[1] - M.CORPO_Z[0]});
const vec4 VISOR = vec4({M.TELA_RET[0] + 5}, {M.TELA_RET[1] + 4}, {M.TELA_RET[2] - 10}, {M.TELA_RET[3] - 8});
const vec2 GIRO = vec2({M.BOTAO_CENTRO[0]}, {M.BOTAO_CENTRO[1]});
const vec2 ALTURAS = vec2({M.ALTURAS[0]}, {M.ALTURAS[1]});
""" + """
uniform sampler2D paleta;
vec4 material(int i, int linha) { return texelFetch(paleta, ivec2(i, linha), 0); }
vec3 linear(vec3 c) { return pow(c, vec3(2.2)); }
vec3 virar(vec3 p) { return vec3(p.x, INCL.x * p.y - INCL.y * p.z, INCL.y * p.y + INCL.x * p.z); }
vec3 mundo(vec3 p) { return virar(p - vec3(0.0, 0.0, CZ)) + vec3(0.0, 0.0, CZ); }
"""

VERTICE = COMUM + """
in vec3 pos; in vec3 normal; in vec2 dados;
uniform mat4 mvp;
out vec3 v_pos; out vec3 v_mundo; out vec3 v_normal; out float v_altura; flat out int v_id;
void main() {
    v_pos = pos; v_normal = normal; v_id = int(dados.x + 0.5); v_altura = dados.y;
    v_mundo = mundo(pos);
    gl_Position = mvp * vec4(v_mundo, 1.0);
}
"""

FRAGMENTO = COMUM + """
in vec3 v_pos; in vec3 v_mundo; in vec3 v_normal; in float v_altura; flat in int v_id;
uniform sampler2D legendas;
uniform sampler2D visor;
uniform sampler2D alturas;
uniform sampler2D luzes;
uniform sampler2DShadow sombras;
uniform mat4 vista_luz;
uniform vec3 olho;
uniform vec3 dir_luz;
uniform vec2 tamanho;   // do quadro, em pixels
uniform float claro;    // 1 no tema claro
out vec4 saida;

const float PI = 3.14159265;

float acaso(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))); }
float grao(vec3 p) { return fract(sin(dot(floor(p), vec3(12.9898, 78.233, 37.719))) * 43758.5453); }
float grao_liso(vec3 p) {
    vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(grao(i), grao(i + vec3(1,0,0)), f.x), mix(grao(i + vec3(0,1,0)), grao(i + vec3(1,1,0)), f.x), f.y),
               mix(mix(grao(i + vec3(0,0,1)), grao(i + vec3(1,0,1)), f.x), mix(grao(i + vec3(0,1,1)), grao(i + vec3(1,1,1)), f.x), f.y), f.z);
}

// quanto da luz principal chega: várias amostras em disco, para a borda da sombra ficar macia
float sol(vec3 p, vec3 n, float raio) {
    vec4 q = vista_luz * vec4(p + n * 0.9, 1.0);
    vec3 s = q.xyz * 0.5 + 0.5;
    if (any(lessThan(s.xy, vec2(0.0))) || any(greaterThan(s.xy, vec2(1.0)))) return 1.0;
    float a0 = acaso(gl_FragCoord.xy) * 2.0 * PI, soma = 0.0;
    for (int i = 0; i < 12; i++) {
        float r = sqrt((float(i) + 0.5) / 12.0) * raio, a = a0 + float(i) * 2.39996;
        soma += texture(sombras, vec3(s.xy + r * vec2(cos(a), sin(a)), s.z - 0.0006));
    }
    return soma / 12.0;
}

// quanto do céu as teclas vizinhas escondem, pelo mapa de alturas visto de cima
float ceu_aberto(vec3 p, vec3 n) {
    float a0 = acaso(gl_FragCoord.yx + 17.0) * PI * 0.25, soma = 0.0, pesos = 0.0;
    for (int i = 0; i < 8; i++) {
        float a = a0 + float(i) * PI * 0.25;
        vec2 d = vec2(cos(a), sin(a));
        float peso = max(0.0, n.y + 1.1 * dot(d, n.xz)) + 0.02, horizonte = 0.0;
        for (int k = 0; k < 3; k++) {
            float r = k == 0 ? 2.2 : (k == 1 ? 6.0 : 14.0);
            vec2 uv = (p.xz + n.xz * 0.6 + d * r - AREA.xy) / AREA.zw;
            if (any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0)))) continue;
            float h = mix(ALTURAS.y, ALTURAS.x, texture(alturas, uv).r) - p.y - 0.4;
            horizonte = max(horizonte, h / sqrt(h * h + r * r));
        }
        soma += peso * (1.0 - max(horizonte, 0.0)); pesos += peso;
    }
    return soma / pesos;
}

// estúdio: teto claro, uma caixa de luz grande atrás e uma faixa à direita
vec3 estudio(vec3 d, float aspereza) {
    float b = mix(0.05, 0.9, aspereza);
    vec3 c = mix(vec3(0.09, 0.09, 0.10), vec3(0.40, 0.41, 0.43), smoothstep(-0.3, 1.0, d.y));
    if (d.y > 0.02) {
        vec2 p = d.xz / d.y;
        vec2 q = abs(p - vec2(-0.45, -0.95)) - vec2(1.0, 0.42);
        c += vec3(2.3, 2.25, 2.15) * (1.0 - smoothstep(-b, b, max(q.x, q.y))) * mix(1.0, 0.45, aspereza);
        q = abs(p - vec2(2.3, 0.3)) - vec2(0.35, 1.6);
        c += vec3(0.75, 0.82, 0.95) * (1.0 - smoothstep(-b, b, max(q.x, q.y))) * mix(1.0, 0.45, aspereza);
    }
    return c;
}

vec3 tom(vec3 x) {      // curva de filme: segura os claros sem lavar as cores
    x *= 0.92;
    return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}

void main() {
    vec3 nl = normalize(v_normal), v = normalize(olho - v_mundo), l = normalize(dir_luz);

    if (v_id == MESA) {
        vec2 q = abs(v_mundo.xz - (AREA.xy + AREA.zw * 0.5)) - AREA.zw * 0.5 + 8.0;
        float fora = length(max(q, 0.0));
        vec2 b = min(gl_FragCoord.xy, tamanho - gl_FragCoord.xy) / tamanho;
        float some = exp(-fora * fora / 9000.0) * smoothstep(0.0, 0.10, b.x) * smoothstep(0.0, 0.14, b.y) * smoothstep(0.10, 0.55, v.y);
        float s = sol(v_mundo, vec3(0.0, 1.0, 0.0), 0.012);
        float encosto = 1.0 - 0.75 * exp(-fora / 9.0);
        float luz = (0.35 + 0.65 * s) * encosto;
        vec3 mesa = mix(vec3(0.17, 0.175, 0.19), vec3(0.93, 0.93, 0.94), claro) * luz;
        float a = some * mix(0.85, 1.0, claro);
        // no claro, só escurece o fundo; no escuro, é uma mesa iluminada que some nas bordas
        saida = claro > 0.5 ? vec4(vec3(0.0), a * (1.0 - luz) * 0.55) : vec4(mesa * a, a);
        return;
    }

    bool tecla = v_id < CORPO;
    vec3 base = linear(material(v_id, 0).rgb);
    float aspereza = 0.62, metal = 0.0, espec = 0.04;
    float textura = 0.0, tinta = 0.0;
    float longe = clamp(fwidth(v_pos.x) + fwidth(v_pos.z) + fwidth(v_pos.y), 0.0, 1.0);
    vec3 n = nl;

    if (tecla) {
        float topo = smoothstep(0.80, 0.95, nl.y) * step(0.95, v_altura);
        tinta = smoothstep(0.12, 0.62, texture(legendas, (v_pos.xz - AREA.xy) / AREA.zw, -1.2).r) * topo;
        base = mix(base, linear(material(v_id, 2).rgb), tinta);
        textura = 0.05; aspereza = 0.60; espec = mix(0.04, 0.012, tinta);
    } else if (v_id == CORPO) {
        float serigrafia = texture(legendas, (v_pos.xz - AREA.xy) / AREA.zw, -1.2).r * step(0.99, nl.y);
        base = mix(base, vec3(dot(base, vec3(0.333)) > 0.3 ? 0.12 : 0.55), serigrafia);
        textura = 0.07; aspereza = 0.55;
    } else if (v_id == BOTAO) {
        aspereza = 0.42; textura = 0.03;
        if (nl.y < 0.5) {       // recartilhado em losangos
            float a = atan(v_pos.z - GIRO.y, v_pos.x - GIRO.x) * 38.0;
            float y = v_pos.y * 2.1;
            vec2 g = vec2(sin(a + y), sin(a - y));
            vec3 lado = normalize(vec3(-nl.z, 0.0, nl.x));
            n = normalize(nl + (lado * (g.x + g.y) + vec3(0.0, 1.0, 0.0) * (g.x - g.y)) * 0.32);
            base *= 0.55 + 0.45 * smoothstep(-0.6, 0.8, cos(a + y) * cos(a - y));
            aspereza = 0.34; espec = 0.08;
        }
    } else if (v_id == ARO) {
        metal = 1.0; aspereza = 0.22;
        float a = atan(v_pos.z - GIRO.y, v_pos.x - GIRO.x);
        base *= 0.82 + 0.18 * sin(a * 110.0);
    } else if (v_id == TELA) {
        aspereza = 0.06; espec = 0.05;
    } else if (v_id == LUZES) {
        aspereza = 0.3;
    }
    if (textura > 0.0) {        // o fosco do plástico; some de longe, para não cintilar
        float perto = 1.0 - smoothstep(0.35, 1.0, longe);
        float g = grao_liso(v_pos * 2.6) - 0.5, h = grao_liso(v_pos.zxy * 2.6 + 31.0) - 0.5;
        n = normalize(n + vec3(g, 0.0, h) * textura * 2.2 * perto);
        base *= 1.0 + (g + h) * textura * 1.3 * mix(0.35, 1.0, perto);
    }

    float ceu = ceu_aberto(v_pos, nl);
    n = virar(n);
    vec3 nm = virar(nl);
    float sombra = sol(v_mundo, nm, 0.0045);
    float nol = max(dot(n, l), 0.0), nov = max(dot(n, v), 0.001);
    vec3 h = normalize(l + v);
    float noh = max(dot(n, h), 0.0), voh = max(dot(v, h), 0.0);
    vec3 f0 = mix(vec3(espec), base, metal);

    // difusa: luz principal, céu e um rebatedor fraco na frente
    vec3 ambiente = mix(vec3(0.08, 0.08, 0.09), vec3(0.33, 0.335, 0.35), 0.5 + 0.5 * n.y);
    ambiente += vec3(0.16, 0.165, 0.18) * max(dot(n, normalize(vec3(0.35, 0.35, 1.0))), 0.0);
    vec3 cor = base * (1.0 - metal) * (ambiente * ceu * ceu + vec3(0.86, 0.83, 0.78) * nol * sombra);
    // reflexo da luz principal (GGX) e do estúdio
    float a2 = pow(aspereza, 4.0), dd = noh * noh * (a2 - 1.0) + 1.0;
    float k = (aspereza + 1.0) * (aspereza + 1.0) / 8.0;
    float g = 1.0 / ((nol * (1.0 - k) + k) * (nov * (1.0 - k) + k));
    vec3 fres = f0 + (1.0 - f0) * pow(1.0 - voh, 5.0);
    cor += fres * a2 / (4.0 * dd * dd) * g * nol * sombra * 0.9;
    vec3 fa = f0 + (max(vec3(1.0 - aspereza), f0) - f0) * pow(1.0 - nov, 5.0);
    cor += 0.7 * fa * estudio(reflect(-v, n), aspereza) * mix(ceu, 1.0, metal) + base * metal * (0.30 + 0.5 * nol);

    // a luz das teclas: enche o vão, sobe pelas laterais e morre antes do topo
    vec2 uv = (v_pos.xz + nl.xz * 3.0 - AREA.xy) / AREA.zw;
    vec3 rgb = linear(texture(luzes, uv).rgb);
    float baixo = v_pos.y - CHAPA_Y;
    if (v_id == CHAPA) cor = base * 0.25 * ceu + rgb * 2.6;
    else if (tecla) cor += rgb * (base * 0.7 + 0.12) * 2.4 * exp(-baixo / 6.5) * (1.0 - smoothstep(0.5, 0.95, nl.y));
    else if (v_id == CORPO && baixo > -0.5 && abs(nl.y) < 0.1) {      // só as paredes dos recortes
        vec2 dentro = AREA.zw * 0.5 - 4.0 - abs(v_pos.xz - AREA.xy - AREA.zw * 0.5);
        cor += rgb * 0.30 * step(0.0, min(dentro.x, dentro.y));
    }

    if (v_id == TELA && nl.y > 0.9) {
        vec2 t = (v_pos.xz - VISOR.xy) / VISOR.zw;
        if (all(greaterThan(t, vec2(0.0))) && all(lessThan(t, vec2(1.0)))) cor += linear(texture(visor, t).rgb) * 1.25;
    }
    if (v_id == CORPO) cor *= mix(0.45, 1.0, smoothstep(0.0, 26.0, v_mundo.y - (MESA_Y)));
    saida = vec4(pow(tom(cor), vec3(1.0 / 2.2)), 1.0);
}
"""

# só a profundidade: serve ao mapa de sombras (com a inclinação) e ao de alturas (sem)
VERTICE_FUNDO = COMUM + """
in vec3 pos; in vec3 normal; in vec2 dados;
uniform mat4 mvp; uniform float inclina;
void main() {
    gl_Position = mvp * vec4(inclina > 0.5 ? mundo(pos) : pos, 1.0);
    if (int(dados.x + 0.5) == MESA) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
}
"""
FRAGMENTO_FUNDO = "out vec4 saida; void main() { saida = vec4(1.0); }"

VERTICE_LUZES = COMUM + """
in vec3 pos; in vec2 local; in vec2 meia; in float id;
out vec2 v_local; out vec2 v_meia; flat out vec3 v_luz;
void main() {
    v_local = local; v_meia = meia; v_luz = material(int(id + 0.5), 1).rgb;
    gl_Position = vec4((pos.xz - AREA.xy) / AREA.zw * 2.0 - 1.0, 0.0, 1.0);
}
"""
FRAGMENTO_LUZES = """
in vec2 v_local; in vec2 v_meia; flat in vec3 v_luz;
out vec4 saida;
void main() {
    float fora = length(max(abs(v_local) - v_meia, 0.0));
    saida = vec4(v_luz * 0.62 * exp(-fora * 0.13) * (1.0 - smoothstep(24.0, 34.0, fora)), 1.0);
}
"""

VERTICE_TELA = """
in vec2 pos; out vec2 uv;
void main() { uv = pos * 0.5 + 0.5; gl_Position = vec4(pos, 0.0, 1.0); }
"""
FRAGMENTO_TELA = """
in vec2 uv; uniform sampler2D imagem; out vec4 saida;
void main() { saida = texture(imagem, uv); }
"""
